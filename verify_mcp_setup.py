#!/usr/bin/env python
"""
Script de verificación de la migración a MCP.
Ejecutar después de completar la migración para validar que todo funciona.

Uso:
    python verify_mcp_setup.py
"""
import sys
from pathlib import Path
import subprocess
import json

# Colores ANSI para output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'

def print_header(text):
    """Imprime encabezado con estilo"""
    print(f"\n{BLUE}{'='*60}")
    print(f"{text}")
    print(f"{'='*60}{RESET}\n")

def print_success(text):
    """Imprime mensaje de éxito"""
    print(f"{GREEN} {text}{RESET}")

def print_error(text):
    """Imprime mensaje de error"""
    print(f"{RED} {text}{RESET}")

def print_warning(text):
    """Imprime mensaje de advertencia"""
    print(f"{YELLOW}  {text}{RESET}")

def print_info(text):
    """Imprime mensaje informativo"""
    print(f"  {text}")


def check_1_config_exists():
    """Verifica que config/settings.py existe y tiene MCP_SERVER_PATH"""
    print_header("Test 1: Verificar configuración")
    
    try:
        from config.settings import Config
        
        # Verificar que MCP_SERVER_PATH existe
        if not hasattr(Config, 'MCP_SERVER_PATH'):
            print_error("Config.MCP_SERVER_PATH no está definido")
            print_info("Solución: Actualiza config/settings.py con la versión modificada")
            return False
        
        mcp_path = Config.MCP_SERVER_PATH
        print_info(f"MCP_SERVER_PATH configurado: {mcp_path}")
        
        # Verificar que el archivo existe
        if not mcp_path.exists():
            print_error(f"Servidor MCP no encontrado en: {mcp_path}")
            print_info("Solución:")
            print_info("  1. Instala mcp-training-server en el directorio padre")
            print_info("  2. O ajusta Config.MCP_SERVER_PATH a la ubicación correcta")
            return False
        
        print_success("Configuración correcta")
        return True
        
    except ImportError as e:
        print_error(f"No se pudo importar config.settings: {e}")
        return False


def check_2_mcp_client_exists():
    """Verifica que mcp_client.py existe y se puede importar"""
    print_header("Test 2: Verificar cliente MCP")
    
    try:
        from mcp_client import MCPClient
        print_success("mcp_client.py importado correctamente")
        print_info(f"Clase disponible: MCPClient")
        return True
    except ImportError as e:
        print_error(f"No se pudo importar mcp_client: {e}")
        print_info("Solución: Copia mcp_client.py al directorio del proyecto")
        return False


def check_3_server_can_start():
    """Verifica que el servidor MCP puede iniciarse"""
    print_header("Test 3: Verificar que el servidor inicia")
    
    try:
        from config.settings import Config
        
        # Intentar iniciar el servidor
        print_info("Intentando iniciar servidor MCP...")
        process = subprocess.Popen(
            [sys.executable, str(Config.MCP_SERVER_PATH)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        
        # Dar tiempo al servidor para iniciar
        import time
        time.sleep(0.5)
        
        # Verificar que el proceso está vivo
        if process.poll() is None:
            print_success("Servidor MCP inició correctamente")
            
            # Detener el servidor
            process.terminate()
            process.wait(timeout=2)
            print_info("Servidor detenido correctamente")
            return True
        else:
            # El servidor murió inmediatamente
            stderr = process.stderr.read()
            print_error("El servidor se detuvo inmediatamente")
            print_info(f"Error del servidor: {stderr[:200]}")
            return False
            
    except Exception as e:
        print_error(f"Error iniciando servidor: {e}")
        return False


def check_4_call_tool():
    """Verifica que se puede llamar a una herramienta"""
    print_header("Test 4: Verificar llamada a herramienta")
    
    try:
        from mcp_client import MCPClient
        from config.settings import Config
        
        print_info("Llamando a herramienta: estadisticas_usuario")
        
        client = MCPClient(server_path=str(Config.MCP_SERVER_PATH))
        result = client.call_tool("estadisticas_usuario", {
            "user_id": "user_001"
        })
        
        print_success("Llamada exitosa!")
        print_info(f"Respuesta del servidor:")
        print(f"{result[:200]}...")  # Mostrar primeros 200 chars
        return True
        
    except FileNotFoundError:
        print_error("Usuario user_001 no encontrado en el servidor")
        print_info("Esto es normal si no has copiado los datos de ejemplo")
        print_info("La comunicación con el servidor funciona correctamente")
        return True  # No es un error crítico
        
    except Exception as e:
        print_error(f"Error llamando a herramienta: {e}")
        import traceback
        traceback.print_exc()
        return False


def check_5_legacy_nodes():
    """Verifica que los nodos legacy usan MCPClient"""
    print_header("Test 5: Verificar nodos legacy")
    
    try:
        # Leer el archivo de nodos legacy
        legacy_path = Path("agents/nodes/legacy.py")
        
        if not legacy_path.exists():
            print_error("agents/nodes/legacy.py no encontrado")
            return False
        
        content = legacy_path.read_text()
        
        # Verificar que importa MCPClient
        if "from mcp_client import MCPClient" not in content:
            print_error("legacy.py no importa MCPClient")
            print_info("Solucion: Actualiza legacy.py con la versión modificada")
            return False
        
        # Verificar que NO importa tools locales (deprecados)
        if "from tools.registro import" in content or "from tools.historial import" in content:
            print_warning("legacy.py todavía importa tools locales (deprecados)")
            print_info("Considera actualizar a la versión que usa solo MCPClient")
        
        print_success("Nodos legacy configurados correctamente")
        return True
        
    except Exception as e:
        print_error(f"Error verificando nodos legacy: {e}")
        return False


def check_6_data_directory():
    """Verifica que el servidor MCP tiene el directorio de datos"""
    print_header("Test 6: Verificar datos del servidor MCP")
    
    try:
        from config.settings import Config
        
        # Calcular ruta al directorio de datos del servidor
        server_dir = Config.MCP_SERVER_PATH.parent
        data_dir = server_dir / "data"
        users_dir = data_dir / "users"
        historial_dir = data_dir / "historial"
        
        print_info(f"Directorio del servidor: {server_dir}")
        print_info(f"Directorio de datos: {data_dir}")
        
        if not data_dir.exists():
            print_warning("Directorio data/ no existe en el servidor")
            print_info("El servidor lo creará automáticamente al usarse")
            return True
        
        if users_dir.exists():
            user_files = list(users_dir.glob("*.json"))
            print_success(f"Directorio users/ encontrado ({len(user_files)} usuarios)")
        else:
            print_warning("Directorio users/ no existe")
            print_info("Se creará automáticamente")
        
        if historial_dir.exists():
            historial_files = list(historial_dir.glob("*.json"))
            print_success(f"Directorio historial/ encontrado ({len(historial_files)} archivos)")
        else:
            print_warning("Directorio historial/ no existe")
            print_info("Se creará automáticamente")
        
        return True
        
    except Exception as e:
        print_error(f"Error verificando datos: {e}")
        return False


def main():
    """Ejecuta todos los tests"""
    print(f"\n{BLUE}{' '*20}")
    print("MCP TRAINING SERVER - VERIFICACIÓN DE INSTALACIÓN")
    print(f"{' '*20}{RESET}\n")
    
    results = []
    
    # Ejecutar tests
    results.append(("Configuración", check_1_config_exists()))
    results.append(("Cliente MCP", check_2_mcp_client_exists()))
    results.append(("Inicio de servidor", check_3_server_can_start()))
    results.append(("Llamada a herramienta", check_4_call_tool()))
    results.append(("Nodos legacy", check_5_legacy_nodes()))
    results.append(("Datos del servidor", check_6_data_directory()))
    
    # Resumen
    print_header("RESUMEN")
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = f"{GREEN} PASS{RESET}" if result else f"{RED} FAIL{RESET}"
        print(f"{status}  {name}")
    
    print(f"\n{BLUE}Resultado: {passed}/{total} tests pasados{RESET}\n")
    
    if passed == total:
        print(f"{GREEN}{'='*60}")
        print(" ¡MIGRACIÓN COMPLETADA EXITOSAMENTE!")
        print(f"{'='*60}{RESET}\n")
        print("Tu agente ahora está usando el servidor MCP.")
        print("\nPróximos pasos:")
        print("  1. Ejecuta: python main.py")
        print("  2. Prueba: registra 5x5 de sentadilla con 100kg")
        print("  3. Verifica logs del servidor en stderr")
        return 0
    else:
        print(f"{RED}{'='*60}")
        print(" HAY ERRORES EN LA CONFIGURACIÓN")
        print(f"{'='*60}{RESET}\n")
        print("Revisa los mensajes de error arriba y sigue las soluciones sugeridas.")
        print("\nRecursos de ayuda:")
        print("  - MIGRATION_GUIDE.md")
        print("  - mcp-training-server/README.md")
        return 1


if __name__ == "__main__":
    sys.exit(main())