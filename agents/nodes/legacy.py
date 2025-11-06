# FILENAME: agents/nodes/legacy.py
# -----------------------------------------------------------------------------
# Nodos Legacy - VERSIÓN MODIFICADA PARA MCP
# 
# CAMBIOS PRINCIPALES:
#  Eliminadas importaciones de tools/ locales
#  Añadida importación de MCPClient
#  Las llamadas a herramientas ahora van al servidor MCP
#  Se mantiene el parseo con LLM intacto
# -----------------------------------------------------------------------------

from typing import Optional

# LangChain and Project Imports
from agents.graph_state import GraphState
from utils.logger import setup_logger
from config.settings import Config

# --- 💡 MODIFICACIÓN: Importar MCPClient en lugar de tools locales 💡 ---
from mcp_client import MCPClient
# ------------------------------------------------------------------

# --- 💡 MODIFICACIÓN: Importaciones para parseo con LLM (sin cambios) 💡 ---
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.exceptions import OutputParserException
from pydantic import BaseModel, Field
# ------------------------------------------------------------------

logger = setup_logger(__name__)

# --- 💡 MODIFICACIÓN: Modelo Pydantic para parseo (sin cambios) 💡 ---
class EjercicioEstructurado(BaseModel):
    """Estructura de datos para un ejercicio parseado por LLM"""
    ejercicio: str = Field(..., description="Nombre del ejercicio")
    series: int = Field(..., description="Número de series")
    repeticiones: int = Field(..., description="Repeticiones por serie")
    peso_kg: float = Field(..., description="Peso en kg")
# ------------------------------------------------------------------


# -----------------------------------------------------------------------------
# FUNCIÓN AUXILIAR: PARSEO CON LLM (SIN CAMBIOS)
# -----------------------------------------------------------------------------

def _parse_with_llm(user_message: str) -> Optional[EjercicioEstructurado]:
    """
    Usa un LLM para extraer datos de ejercicio del lenguaje natural.
    
    NOTA: Esta función NO cambió, sigue usando el LLM para parsear.
    
    Args:
        user_message: Mensaje del usuario (ej: "hice 5x5 de sentadilla con 100kg")
        
    Returns:
        Objeto EjercicioEstructurado o None si falla
    """
    logger.debug(f"Intentando parsear con LLM: '{user_message}'")

    # 1. Definir el parser Pydantic
    parser = PydanticOutputParser(pydantic_object=EjercicioEstructurado)

    # 2. Definir el Prompt
    prompt_template = """
    Eres un asistente que extrae información de ejercicios de un texto en lenguaje natural.
    Analiza el siguiente texto del usuario y extrae SOLAMENTE los 4 campos requeridos.
    
    Texto del usuario:
    "{user_message}"
    
    Campos a extraer:
    - ejercicio: str (ej. "sentadilla", "press de banca")
    - series: int
    - repeticiones: int
    - peso_kg: float
    
    Ejemplo 1:
    Usuario: "acabo de terminar 5 series de 10 reps haciendo sentadilla con 180 kg"
    JSON: {{"ejercicio": "sentadilla", "series": 5, "repeticiones": 10, "peso_kg": 180.0}}
    
    Ejemplo 2:
    Usuario: "hice 3x12 de curl de bíceps con 20"
    JSON: {{"ejercicio": "curl de bíceps", "series": 3, "repeticiones": 12, "peso_kg": 20.0}}
    
    Ejemplo 3:
    Usuario: "registra 50 lagartijas"
    JSON: {{"ejercicio": "lagartijas", "series": 1, "repeticiones": 50, "peso_kg": 0.0}}

    Formato de salida (SOLO JSON):
    {format_instructions}
    """
    
    prompt = ChatPromptTemplate.from_template(
        template=prompt_template,
        partial_variables={"format_instructions": parser.get_format_instructions()}
    )

    # 3. Definir el LLM
    try:
        llm = ChatOpenAI(model=Config.LLM_MODEL_EXTRACT, temperature=0.0)
    except Exception as e:
        logger.error(f"No se pudo inicializar ChatOpenAI: {e}")
        return None

    # 4. Crear y ejecutar la cadena
    chain = prompt | llm | parser

    try:
        parsed_data = chain.invoke({"user_message": user_message})
        logger.info(f"LLM parseó exitosamente: {parsed_data}")
        return parsed_data
    except OutputParserException as e:
        logger.warning(f"Error del parser LLM: {e}")
        return None
    except Exception as e:
        logger.error(f"Error inesperado en parseo LLM: {e}")
        return None


# -----------------------------------------------------------------------------
# NODO: CALL LEGACY REGISTER (MODIFICADO PARA MCP)
# -----------------------------------------------------------------------------

def call_legacy_register(state: GraphState) -> GraphState:
    """
    Nodo: call_legacy_register
    
    Wrapper para la herramienta legacy 'registrar_ejercicio'.
    
    CAMBIOS:
    -  Ya NO importa ni llama a tools.registro directamente
    -  Ahora usa MCPClient para llamar al servidor MCP
    -  El parseo con LLM se mantiene sin cambios

    Args:
        state (GraphState): Estado con user_id y user_message.

    Returns:
        GraphState: Estado actualizado con respuesta_usuario o error.
    """
    logger.info("--- Entering Legacy Register Node (MCP Version) ---")
    user_id = state.get("user_id")
    user_message = state.get("user_message", "")

    if not user_id:
        state["error"] = "User ID faltante para call_legacy_register"
        state["step_completed"] = "call_legacy_register_error"
        return state

    try:
        # ═══════════════════════════════════════════════════════════════
        # PASO 1: Parsear mensaje con LLM (SIN CAMBIOS)
        # ═══════════════════════════════════════════════════════════════
        logger.info(f"Iniciando parseo con LLM para: '{user_message}'")
        ejercicio_data = _parse_with_llm(user_message)

        if not ejercicio_data:
            logger.warning(f"El LLM no pudo parsear el mensaje: {user_message}")
            state["error"] = "No pude entender los detalles de tu ejercicio."
            state["step_completed"] = "call_legacy_register_error"
            return state

        # ═══════════════════════════════════════════════════════════════
        # PASO 2: Llamar al servidor MCP (MODIFICADO)
        # ═══════════════════════════════════════════════════════════════
        logger.info(f"Llamando al servidor MCP para registrar ejercicio")
        
        # Preparar argumentos para el MCP
        mcp_arguments = {
            "user_id": user_id,
            "ejercicio": ejercicio_data.ejercicio,
            "series": ejercicio_data.series,
            "repeticiones": ejercicio_data.repeticiones,
            "peso_kg": ejercicio_data.peso_kg
        }
        
        # Llamar al MCP server
        mcp_client = MCPClient(server_path=str(Config.MCP_SERVER_PATH))
        respuesta_tool = mcp_client.call_tool(
            tool_name="registrar_ejercicio",
            arguments=mcp_arguments
        )
        
        logger.info(f"Respuesta del MCP: {respuesta_tool}")

        # ═══════════════════════════════════════════════════════════════
        # PASO 3: Éxito
        # ═══════════════════════════════════════════════════════════════
        state["respuesta_usuario"] = respuesta_tool
        state["step_completed"] = "call_legacy_register"
        logger.info(f"Registro legacy exitoso para {user_id}")

    except ValueError as e:
        # Error de la herramienta MCP (ej: validación fallida)
        logger.error(f"Error de validación en MCP: {e}")
        state["error"] = f"Error registrando ejercicio: {str(e)}"
        state["step_completed"] = "call_legacy_register_error"
        
    except RuntimeError as e:
        # Error de comunicación con MCP
        logger.error(f"Error de comunicación con MCP: {e}")
        state["error"] = f"Error comunicándose con el servidor: {str(e)}"
        state["step_completed"] = "call_legacy_register_error"
        
    except Exception as e:
        # Cualquier otro error
        logger.exception(f"Error en call_legacy_register: {e}")
        state["error"] = f"Error interno al registrar ejercicio: {str(e)}"
        state["step_completed"] = "call_legacy_register_error"

    logger.info("--- Exiting Legacy Register Node ---")
    return state


# -----------------------------------------------------------------------------
# NODO: CALL LEGACY QUERY (MODIFICADO PARA MCP)
# -----------------------------------------------------------------------------

def call_legacy_query(state: GraphState) -> GraphState:
    """
    Nodo: call_legacy_query
    
    Wrapper para la herramienta legacy 'consultar_historial'.
    
    CAMBIOS:
    -  Ya NO importa ni llama a tools.historial directamente
    -  Ahora usa MCPClient para llamar al servidor MCP

    Args:
        state (GraphState): Estado con user_id.

    Returns:
        GraphState: Estado actualizado con respuesta_usuario o error.
    """
    logger.info("--- Entering Legacy Query Node (MCP Version) ---")
    user_id = state.get("user_id")

    if not user_id:
        state["error"] = "User ID faltante para call_legacy_query"
        state["step_completed"] = "call_legacy_query_error"
        return state

    try:
        # ═══════════════════════════════════════════════════════════════
        # PASO 1: Llamar al servidor MCP (MODIFICADO)
        # ═══════════════════════════════════════════════════════════════
        logger.info(f"Llamando al servidor MCP para consultar historial")
        
        # Preparar argumentos
        mcp_arguments = {
            "user_id": user_id,
            "ultimos_n": 7  # Por defecto 7 ejercicios
        }
        
        # Llamar al MCP server
        mcp_client = MCPClient(server_path=str(Config.MCP_SERVER_PATH))
        respuesta_tool = mcp_client.call_tool(
            tool_name="consultar_historial",
            arguments=mcp_arguments
        )
        
        logger.info(f"Respuesta del MCP: {respuesta_tool[:100]}...")

        # ═══════════════════════════════════════════════════════════════
        # PASO 2: Éxito
        # ═══════════════════════════════════════════════════════════════
        state["respuesta_usuario"] = respuesta_tool
        state["step_completed"] = "call_legacy_query"
        logger.info(f"Consulta legacy exitosa para {user_id}")

    except ValueError as e:
        # Error de la herramienta MCP
        logger.error(f"Error en herramienta MCP: {e}")
        state["error"] = f"Error consultando historial: {str(e)}"
        state["step_completed"] = "call_legacy_query_error"
        
    except RuntimeError as e:
        # Error de comunicación con MCP
        logger.error(f"Error de comunicación con MCP: {e}")
        state["error"] = f"Error comunicándose con el servidor: {str(e)}"
        state["step_completed"] = "call_legacy_query_error"
        
    except Exception as e:
        # Cualquier otro error
        logger.exception(f"Error en call_legacy_query: {e}")
        state["error"] = f"Error interno al consultar historial: {str(e)}"
        state["step_completed"] = "call_legacy_query_error"

    logger.info("--- Exiting Legacy Query Node ---")
    return state