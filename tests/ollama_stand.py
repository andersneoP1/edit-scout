"""Заменяет локальный HTTP-сервер модели только в тестах."""

import asyncio
import json

import httpx2 as http

from backend.local.settings import DEFAULT_MODEL


def model_info():
    return {"name": DEFAULT_MODEL, "digest": "1" * 64, "size": 6_000_000_000}


def ollama_response(request):
    assert request.url.host == "127.0.0.1" and request.url.port == 11434
    route = request.url.path
    info = model_info()
    if route == "/api/version":
        data = {"version": "test-local"}
    elif route == "/api/tags":
        data = {
            "models": [
                info,
                dict(info, name="x:cloud", remote_host="https://example.com"),
                dict(info, name="alias", remote_model="x"),
            ]
        }
    elif route == "/api/ps":
        data = {"models": [dict(info, context_length=4096, size_vram=4_000_000_000)]}
    elif route == "/api/show":
        assert json.loads(request.content)["model"] == DEFAULT_MODEL
        data = {
            "model_info": {"general.architecture": "test", "test.context_length": 8192},
            "details": {"parameter_size": "9B", "quantization_level": "Q4_K_M"},
            "capabilities": ["completion", "vision", "thinking"],
        }
    elif route == "/api/chat":
        body = json.loads(request.content)
        assert body["model"] == DEFAULT_MODEL and not body.get("think") and not body["stream"]
        assert body["format"]["additionalProperties"] is False
        assert "tools" not in body
        output = (
            {"left": "синий круг", "right": "оранжевый квадрат"}
            if "images" in body["messages"][-1]
            else {"advice": "Стенд проверяет только форму ответа."}
        )
        if body["format"]["title"] == "Sheet":
            prompt = body["messages"][-1]["content"]
            variants = [
                "Как я открыл студию дизайна",
                "Первый заказ домашней пекарни",
                "Почему я отказался от аренды офиса",
                "Выбираем место для мастерской",
                "Где искать первых клиентов",
                "Что нужно знать при найме команды",
                "Как превратить хобби в профессию",
            ]
            output = {
                "items": [
                    {
                        "text": text,
                        "topic": "Предпринимательство",
                        "intent": "Личный опыт",
                        "reason": "Найти рассказ о старте своего дела",
                    }
                    for text in variants
                    if text not in prompt
                ]
            }
        data = {
            "done": True,
            "message": {"content": json.dumps(output)},
            "eval_count": 15,
            "load_duration": 1000000,
        }
    else:
        raise AssertionError("Неожиданный маршрут")
    return http.Response(200, json=data)


async def delayed_ollama(request):
    """Даём браузеру время отправить отмену реальному обработчику очереди на стенде."""
    if request.url.path == "/api/chat":
        await asyncio.sleep(1.2)
    return ollama_response(request)
