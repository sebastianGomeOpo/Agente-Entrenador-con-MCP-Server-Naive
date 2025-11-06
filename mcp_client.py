"""
Cliente MCP para comunicación con el servidor de entrenamiento.
Se comunica via stdio usando JSON-RPC 2.0.

Este cliente gestiona:
- Inicio/detención del proceso del servidor
- Envío de requests JSON-RPC
- Lectura de responses
- Manejo de errores de comunicación
"""
import json
import subprocess
import sys
import logging
from typing import Dict, Any, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class MCPClient:
    """
    Cliente para comunicarse con el servidor MCP via stdio.
    
    Ejemplo de uso:
        client = MCPClient(server_path="/path/to/server.py")
        result = client.call_tool("registrar_ejercicio", {
            "user_id": "user_001",
            "ejercicio": "Sentadilla",
            "series": 5,
            "repeticiones": 5,
            "peso_kg": 100.0
        })
        print(result)  # " Registrado: Sentadilla - 5x5 @ 100.0kg"
    """
    
    def __init__(self, server_path: str):
        """
        Inicializa el cliente MCP.
        
        Args:
            server_path: Ruta absoluta al archivo server.py del MCP server
            
        Raises:
            FileNotFoundError: Si el servidor no existe
        """
        self.server_path = Path(server_path)
        
        if not self.server_path.exists():
            raise FileNotFoundError(
                f"Servidor MCP no encontrado en: {self.server_path}\n"
                f"Asegúrate de que mcp-training-server esté instalado."
            )
        
        self.process: Optional[subprocess.Popen] = None
        self._request_id = 0
        logger.info(f"MCPClient inicializado con servidor: {self.server_path}")
    
    def _get_next_request_id(self) -> int:
        """Genera un ID único para cada request."""
        self._request_id += 1
        return self._request_id
    
    def _start_server(self) -> None:
        """
        Inicia el proceso del servidor MCP.
        
        Raises:
            RuntimeError: Si el servidor no puede iniciarse
        """
        try:
            logger.debug(f"Iniciando servidor MCP: {self.server_path}")
            
            self.process = subprocess.Popen(
                [sys.executable, str(self.server_path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1  # Line buffered
            )
            
            logger.info("Proceso del servidor MCP iniciado correctamente")
            
        except Exception as e:
            logger.error(f"Error iniciando servidor MCP: {e}", exc_info=True)
            raise RuntimeError(f"No se pudo iniciar el servidor MCP: {e}")
    
    def _stop_server(self) -> None:
        """Detiene el proceso del servidor MCP."""
        if self.process:
            logger.debug("Deteniendo servidor MCP...")
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
                logger.info("Servidor MCP detenido correctamente")
            except subprocess.TimeoutExpired:
                logger.warning("Timeout esperando al servidor, forzando cierre...")
                self.process.kill()
                self.process.wait()
            except Exception as e:
                logger.error(f"Error deteniendo servidor: {e}")
            finally:
                self.process = None
    
    def call_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        timeout: float = 10.0
    ) -> str:
        """
        Llama a una herramienta del servidor MCP.
        
        Args:
            tool_name: Nombre de la herramienta (ej: "registrar_ejercicio")
            arguments: Argumentos para la herramienta
            timeout: Timeout en segundos para la respuesta
            
        Returns:
            Resultado de la herramienta como string
            
        Raises:
            RuntimeError: Si hay un error de comunicación
            ValueError: Si la herramienta retorna un error
        """
        try:
            # Iniciar servidor para esta llamada
            self._start_server()
            
            # Crear request JSON-RPC
            request_id = self._get_next_request_id()
            request = {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments
                }
            }
            
            logger.debug(f"Enviando request: {tool_name} con args: {arguments}")
            
            # Enviar request
            request_json = json.dumps(request) + '\n'
            self.process.stdin.write(request_json)
            self.process.stdin.flush()
            
            # Leer response
            response_line = self.process.stdout.readline()
            
            if not response_line:
                raise RuntimeError("El servidor no retornó respuesta (EOF)")
            
            response = json.loads(response_line)
            logger.debug(f"Respuesta recibida: {response}")
            
            # Validar response
            if response.get("id") != request_id:
                raise RuntimeError(
                    f"ID de respuesta no coincide: esperado {request_id}, "
                    f"recibido {response.get('id')}"
                )
            
            # Verificar si hay error
            if "error" in response:
                error = response["error"]
                error_msg = error.get("message", "Error desconocido")
                logger.error(f"Error del servidor MCP: {error_msg}")
                raise ValueError(f"Error en herramienta '{tool_name}': {error_msg}")
            
            # Extraer resultado
            if "result" not in response:
                raise RuntimeError("Respuesta sin campo 'result'")
            
            result = response["result"]
            
            # El resultado es una lista con un dict {"type": "text", "text": "..."}
            if isinstance(result, list) and len(result) > 0:
                result_text = result[0].get("text", "")
                logger.info(f"Herramienta '{tool_name}' ejecutada exitosamente")
                return result_text
            else:
                raise RuntimeError(f"Formato de resultado inválido: {result}")
        
        except json.JSONDecodeError as e:
            logger.error(f"Error parseando JSON del servidor: {e}")
            raise RuntimeError(f"Respuesta JSON inválida del servidor: {e}")
        
        except Exception as e:
            logger.error(f"Error en llamada a MCP: {e}", exc_info=True)
            raise
        
        finally:
            # Siempre detener el servidor después de la llamada
            self._stop_server()
    
    def __enter__(self):
        """Context manager: permite usar 'with MCPClient(...) as client:'"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager: asegura que el servidor se detenga"""
        self._stop_server()


# ════════════════════════════════════════════════════════════════════
# FUNCIÓN DE CONVENIENCIA
# ════════════════════════════════════════════════════════════════════

def call_mcp_tool(
    server_path: str,
    tool_name: str,
    arguments: Dict[str, Any]
) -> str:
    """
    Función de conveniencia para llamadas únicas a herramientas MCP.
    
    Args:
        server_path: Ruta al server.py del MCP
        tool_name: Nombre de la herramienta
        arguments: Argumentos para la herramienta
        
    Returns:
        Resultado de la herramienta
        
    Ejemplo:
        result = call_mcp_tool(
            "/path/to/server.py",
            "calcular_1rm",
            {"peso": 100, "repeticiones": 8}
        )
    """
    with MCPClient(server_path) as client:
        return client.call_tool(tool_name, arguments)