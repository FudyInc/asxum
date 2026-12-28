"""Un mismo lote puede llevar mensajes de distintos negocios."""
from . import config, consumo
from .telemetry import motivo_de
from .agents import Concierge
from .backends import FallbackBackend
from .contracts import AgentResponse


class ClaudeNoDisponible(RuntimeError):
    """Sin clave o sin saldo. Repetir la llamada no lo soluciona."""


class FalloBreve(RuntimeError):
    """Conserva los reintentos del SDK y del orquestador."""


class ErrorClaude(AgentResponse):
    def __init__(self, task, error):
        super().__init__(task.task_id, task.agent, "error", {}, config.WHATSAPP_SIN_CLAUDE)
        self.reintentar = isinstance(error, FalloBreve)
        # Código de la causa para la telemetría: el texto del fallo no sale de aquí.
        self.motivo = str(error) or "otro"


class ConciergeWhatsApp(Concierge):
    prompt_file = "concierge-whatsapp-local.md"

    def run(self, task):
        with consumo.a_nombre_de(task.client_id or consumo.cliente_actual()):
            return super().run(task)

    def _backend_error(self, task, error):
        if isinstance(error, (ClaudeNoDisponible, FalloBreve)):
            return ErrorClaude(task, error)
        return super()._backend_error(task, error)


class MotorWhatsApp(FallbackBackend):
    """Resuelve la política en cada llamada, antes de entrar a la cadena de respaldo."""

    def __init__(self, cadena, claude, sin_saldo, avisar):
        super().__init__(cadena.primary, cadena.secondary, cadena.on_fallback)
        self.claude = claude
        self.sin_saldo = sin_saldo
        self.avisar = avisar

    def complete(self, *args, **kwargs):
        cliente = consumo.cliente_actual()
        if cliente is None or cliente in config.WHATSAPP_ENGINE["con_respaldo"]:
            return super().complete(*args, **kwargs)
        self.last_engine = None
        if self.claude is None:
            raise ClaudeNoDisponible()
        try:
            respuesta = self.claude.complete(*args, **kwargs)
            self.last_engine = getattr(self.claude, "model", None)
            return respuesta
        except Exception as exc:
            if consumo.es_falta_de_saldo(exc) or self.sin_saldo(exc):
                try:
                    self.avisar(exc, derivar=True)
                except Exception:
                    pass  # El aviso nunca debe impedir la derivación.
                raise ClaudeNoDisponible("saldo") from None
            # El SDK y converse_result conservan sus reintentos. No registrar el chat.
            raise FalloBreve(motivo_de(exc)) from None


def derivacion(resp, *, ultimo=False):
    if isinstance(resp, ErrorClaude) and (ultimo or not resp.reintentar):
        return {"reply": "", "intent": "handoff", "gap_reason": config.WHATSAPP_SIN_CLAUDE}
