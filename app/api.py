"""FastAPI contracts and helpers for starting/resuming durable LangGraph threads."""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from contextvars import ContextVar
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.config import settings
from app.graph import travel_graph
from app.mcp.providers.service import get_flight_booking_options, get_hotel_detail
from app.schemas import FlightOption, HotelOption, TripRequest, WorkflowMetrics
from app.services import database, quota
from app.services.cost_control import BudgetExceeded
from app.services.llm_errors import LLMProviderError
from app.services.observability import history, lookup_run, run_scope, thread_lock
from app.services.public_demo import visitor_id
from app.services.trip_models import TripModel, available_models, default_model, model_scope

router = APIRouter(prefix="/api/trips", tags=["travel-planner"])
_stream_queue: ContextVar[Any] = ContextVar("stream_queue", default=None)


async def _owned_snapshot(thread_id):
    snapshot = await travel_graph.aget_state(_config(thread_id))
    if not snapshot.values or (
        settings.public_demo and snapshot.values.get("user_id") != visitor_id.get()
    ):
        raise HTTPException(status_code=404, detail="Trip thread not found")
    return snapshot


async def _execute_graph(thread_id, user_id, action, value):
    lock = thread_lock(thread_id)
    if lock.locked():
        raise HTTPException(status_code=409, detail="Trip is already running")
    async with lock:
        if isinstance(value, dict):
            model = value.get("llm_model")
        else:
            snapshot = await travel_graph.aget_state(_config(thread_id))
            model = snapshot.values.get("llm_model")
            if isinstance(value, Command) and not snapshot.interrupts:
                raise HTTPException(status_code=409, detail="Trip is not waiting for input")
        with (
            model_scope(model or default_model(settings)),
            run_scope(thread_id, user_id, action, queue=_stream_queue.get()) as run,
        ):
            try:
                result = await travel_graph.ainvoke(value, config=_config(thread_id))
                run.status = (
                    "awaiting_input"
                    if result.get("__interrupt__")
                    else result.get("status", "completed")
                )
            except asyncio.CancelledError:
                run.status = "cancelled"
                raise
            except BudgetExceeded as exc:
                run.status = "budget_exceeded"
                raise HTTPException(status_code=429, detail=str(exc)) from exc
            except LLMProviderError as exc:
                run.status = "error"
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            except Exception:
                run.status = "error"
                raise
            finally:
                # Preserve real usage and task events across service restarts, including failures.
                await database.save_run(thread_id, run.summary())
    return result


def _stream(operation) -> StreamingResponse:
    async def events():
        queue = asyncio.Queue()

        async def produce():
            token = _stream_queue.set(queue)
            try:
                result = await operation()
                await queue.put({"type": "result", "data": result})
            except Exception as exc:
                detail = exc.detail if isinstance(exc, HTTPException) else type(exc).__name__
                await queue.put({"type": "error", "data": {"message": str(detail)}})
            finally:
                _stream_queue.reset(token)
                await queue.put(None)

        task = asyncio.create_task(produce())
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10)
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if event is None:
                    break
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class StartTripRequest(BaseModel):
    llm_model: TripModel | None = None
    message: str = Field(min_length=3, max_length=4000)
    user_id: str = Field(default="demo-user", min_length=1, max_length=100)


class ResumeTripRequest(BaseModel):
    action: str | None = None
    message: str = Field(default="", max_length=4000)
    selected_flight_id: str | None = None
    hotel_selection_ids: list[str] = Field(default_factory=list)


class OptionDetailRequest(BaseModel):
    option_id: str = Field(min_length=1, max_length=100)


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _interrupt_payload(result: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = result.get("__interrupt__", ())
    if not interrupts:
        return None
    first = interrupts[0]
    value = getattr(first, "value", first)
    return _jsonable(value)


async def _response(thread_id: str, result: dict[str, Any]) -> dict[str, Any]:
    state = {key: _jsonable(value) for key, value in result.items() if key != "__interrupt__"}
    pending = _interrupt_payload(result)
    if pending:
        status = "awaiting_input"
    else:
        status = state.get("status", "running")
    stored = await database.session(thread_id)
    runs = stored["runs"] if stored else history(thread_id)
    return {
        "thread_id": thread_id,
        "status": status,
        "phase": state.get("phase", "unknown"),
        "interrupt": pending,
        "state": state,
        "observability": {
            "runs": runs,
            "latest": runs[-1] if runs else None,
        },
        "messages": stored["messages"] if stored else [],
    }


async def _save_turn(thread_id, result, message):
    pending = _interrupt_payload(result)
    if pending and pending.get("kind") == "clarification":
        reply = "\n".join([pending.get("message", ""), *pending.get("questions", [])])
    elif result.get("status") == "completed":
        reply = "Kế hoạch đã được duyệt. Bạn có thể xem lại trong Chuyến đi của tôi."
    elif result.get("status") == "needs_human":
        reply = "Chưa thể hoàn tất kế hoạch. Hãy kiểm tra thông tin trong lịch trình."
    else:
        reply = "Kế hoạch đã sẵn sàng để bạn xem và điều chỉnh."
    await database.append_turn(thread_id, message, reply)


@router.get("")
async def list_trips():
    identity = visitor_id.get()
    if not identity:
        raise HTTPException(status_code=401, detail="Missing browser visitor ID")
    trips = []
    for row in await database.sessions(identity):
        try:
            result = await get_trip(row["thread_id"])
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        trips.append(
            {
                "id": row["thread_id"],
                "updated": row["updated_at"].isoformat(),
                "result": result,
                "messages": result["messages"],
            }
        )
    return {"trips": trips}


@router.post("/start")
async def start_trip(payload: StartTripRequest) -> dict[str, Any]:
    model = payload.llm_model or default_model(settings)
    if not settings.use_mock_llm and model not in available_models(settings):
        raise HTTPException(503, "Mô hình này chưa được cấu hình. Hãy chọn mô hình khác.")
    thread_id = str(uuid4())
    user_id = visitor_id.get() or payload.user_id
    await database.register_trip(thread_id, user_id)
    initial_state = {
        "thread_id": thread_id,
        "user_id": user_id,
        "raw_request": payload.message,
        "llm_model": model if not settings.use_mock_llm else None,
        "errors": [],
        "warnings": [],
        "trace": [],
        "metrics": WorkflowMetrics(),
    }
    try:
        result = await _execute_graph(thread_id, user_id, "start", initial_state)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Workflow failed: {type(exc).__name__}"
        ) from exc
    await _save_turn(thread_id, result, payload.message)
    return await _response(thread_id, result)


@router.post("/{thread_id}/resume")
async def resume_trip(thread_id: str, payload: ResumeTripRequest) -> dict[str, Any]:
    snapshot = await _owned_snapshot(thread_id)
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Trip thread not found")

    resume_value: dict[str, Any] | str
    if payload.action:
        resume_value = {
            "action": payload.action,
            "feedback": payload.message,
            "selected_flight_id": payload.selected_flight_id,
            "hotel_selection_ids": payload.hotel_selection_ids,
        }
    else:
        resume_value = payload.message
    try:
        result = await _execute_graph(
            thread_id,
            snapshot.values.get("user_id", "demo-user"),
            payload.action or "clarify",
            Command(resume=resume_value),
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Workflow resume failed: {type(exc).__name__}"
        ) from exc
    await _save_turn(thread_id, result, payload.message or "Duyệt kế hoạch với lựa chọn hiện tại.")
    return await _response(thread_id, result)


@router.post("/start/stream")
async def start_trip_stream(payload: StartTripRequest):
    return _stream(lambda: start_trip(payload))


@router.post("/{thread_id}/retry")
async def retry_trip(thread_id: str):
    snapshot = await _owned_snapshot(thread_id)
    if thread_lock(thread_id).locked():
        raise HTTPException(status_code=409, detail="Trợ lý vẫn đang xử lý chuyến đi này.")
    # A disconnected browser may have missed an already completed result.
    if snapshot.interrupts or snapshot.values.get("status") == "completed":
        result = dict(snapshot.values)
        if snapshot.interrupts:
            result["__interrupt__"] = snapshot.interrupts
        return await _response(thread_id, result)
    if not snapshot.next or not any(task.error for task in snapshot.tasks):
        raise HTTPException(
            status_code=409, detail="Chưa có bước bị gián đoạn để thử lại. Hãy kiểm tra trạng thái."
        )
    result = await _execute_graph(
        thread_id,
        snapshot.values.get("user_id", "demo-user"),
        "retry",
        None,
    )
    await _save_turn(thread_id, result, "Thử lại yêu cầu bị gián đoạn.")
    return await _response(thread_id, result)


@router.post("/{thread_id}/retry/stream")
async def retry_trip_stream(thread_id: str):
    return _stream(lambda: retry_trip(thread_id))


@router.post("/{thread_id}/resume/stream")
async def resume_trip_stream(thread_id: str, payload: ResumeTripRequest):
    snapshot = await _owned_snapshot(thread_id)
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Trip thread not found")
    return _stream(lambda: resume_trip(thread_id, payload))


@router.get("/{thread_id}")
async def get_trip(thread_id: str) -> dict[str, Any]:
    snapshot = await _owned_snapshot(thread_id)
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Trip thread not found")
    result = dict(snapshot.values)
    if snapshot.interrupts:
        result["__interrupt__"] = snapshot.interrupts
    return await _response(thread_id, result)


@router.delete("/{thread_id}")
async def delete_trip(thread_id: str):
    snapshot = await _owned_snapshot(thread_id)
    if snapshot.values.get("user_id") != visitor_id.get():
        raise HTTPException(status_code=404, detail="Trip thread not found")
    lock = thread_lock(thread_id)
    if lock.locked():
        raise HTTPException(status_code=409, detail="Trip is already running")
    async with lock:
        await travel_graph.checkpointer.adelete_thread(thread_id)
        await database.execute("DELETE FROM travel_sessions WHERE thread_id = %s", (thread_id,))
    return {"deleted": True}


def _trip_context(snapshot: Any) -> tuple[dict[str, Any], TripRequest]:
    if not snapshot.values:
        raise HTTPException(status_code=404, detail="Trip thread not found")
    values = dict(snapshot.values)
    request = values.get("trip_request")
    if not isinstance(request, TripRequest):
        request = TripRequest.model_validate(request)
    return values, request


def _lookup_response(thread_id: str, result: Any) -> dict[str, Any]:
    quota.record(thread_id, result.provider_call_count)
    response = result.model_dump(mode="json")
    response["external_search_calls_in_thread"] = quota.total(thread_id)
    return response


@router.post("/{thread_id}/flight-booking-options")
async def flight_booking_options(thread_id: str, payload: OptionDetailRequest) -> dict[str, Any]:
    snapshot = await _owned_snapshot(thread_id)
    values, request = _trip_context(snapshot)
    flights = [
        option if isinstance(option, FlightOption) else FlightOption.model_validate(option)
        for option in values.get("flight_options", [])
    ]
    flight = next((option for option in flights if option.id == payload.option_id), None)
    if not flight:
        raise HTTPException(status_code=404, detail="Flight option not found")
    if flight.fare_source in {"google_travel_explore", "separate_tickets"}:
        raise HTTPException(409, "Chưa có thông tin nơi bán cho toàn bộ hành trình này.")
    if not all((request.origin, request.destination, request.departure_date, request.travelers)):
        raise HTTPException(status_code=409, detail="Trip request is incomplete")
    calls = quota.total(thread_id)
    minimum_calls = 1 if flight.booking_token else 2
    allow_live = calls + minimum_calls <= settings.max_external_search_calls_per_plan
    if not allow_live and not settings.use_mock_travel_data:
        raise HTTPException(status_code=409, detail="Đã hết lượt tra cứu trực tuyến của chuyến đi.")
    result = await lookup_run(
        thread_id,
        values.get("user_id", "demo-user"),
        "flight_lookup",
        get_flight_booking_options,
        flight=flight,
        origin=request.origin,
        destination=request.destination,
        departure_date=request.departure_date,
        return_date=request.return_date,
        adults=request.travelers,
        allow_live=allow_live,
    )
    return _lookup_response(thread_id, result)


@router.post("/{thread_id}/hotel-details")
async def hotel_details(thread_id: str, payload: OptionDetailRequest) -> dict[str, Any]:
    snapshot = await _owned_snapshot(thread_id)
    values, request = _trip_context(snapshot)
    hotels = [
        option if isinstance(option, HotelOption) else HotelOption.model_validate(option)
        for option in values.get("hotel_options", [])
    ]
    hotel = next((option for option in hotels if option.id == payload.option_id), None)
    if not hotel:
        raise HTTPException(status_code=404, detail="Hotel option not found")
    if not all(
        (request.destination, request.departure_date, request.return_date, request.travelers)
    ):
        raise HTTPException(status_code=409, detail="Trip request is incomplete")
    calls = quota.total(thread_id)
    if (calls >= settings.max_external_search_calls_per_plan
            and not settings.use_mock_travel_data and hotel.source != "serpapi"):
        raise HTTPException(status_code=409, detail="Đã hết lượt tra cứu trực tuyến của chuyến đi.")
    result = await lookup_run(
        thread_id,
        values.get("user_id", "demo-user"),
        "hotel_lookup",
        get_hotel_detail,
        hotel=hotel,
        destination=request.destination,
        check_in_date=request.departure_date,
        check_out_date=request.return_date,
        adults=request.travelers,
        allow_live=calls < settings.max_external_search_calls_per_plan,
    )
    return _lookup_response(thread_id, result)
