"""画面に必要なデータを1回でまとめて返すAPI

GET  /api/state   画面全体の状態
POST /api/reset   サンプルデータに戻す
"""
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, jsonify, session

from extensions import db
from models import (
    AgendaItem,
    Duty,
    HealthReminder,
    HEALTH_REMINDERS,
    Item,
    IcebreakerAnswer,
    MeetingNote,
    Member,
    Project,
    daily_icebreaker,
    now_ms,
)
from seed import reset
from services.knowledge import build_dict
from services.team import DUTY_DEFS, build_alerts, member_loads, suggest_member
from .helpers import current_workspace_id, get_workspace_duty_key

bp = Blueprint("api_state", __name__, url_prefix="/api")


@bp.get("/state")
def state():
    workspace = current_workspace_id()
    today = datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat()
    prompt_id, prompt = daily_icebreaker(workspace, today)
    project = Project.query.filter_by(workspace_id=workspace).first()
    members = Member.query.filter_by(workspace_id=workspace).order_by(Member.sort).all()
    items = Item.query.filter_by(workspace_id=workspace).order_by(Item.ts).all()
    duty_members = {
        duty.key: duty.member_id or ""
        for duty in Duty.query.filter_by(workspace_id=workspace).all()
    }
    duties = {
        key: duty_members.get(get_workspace_duty_key(key), "")
        for key, *_ in DUTY_DEFS
    }
    loads = member_loads(members, items)

    suggestions = {
        str(i.id): suggest_member(i.text, members, loads)
        for i in items
        if i.kind == "todo" and not i.who and not i.ok
    }
    latest_reminder = (
        HealthReminder.query.filter_by(workspace_id=workspace)
        .filter(HealthReminder.created_at >= now_ms() - 24 * 60 * 60 * 1000)
        .order_by(HealthReminder.created_at.desc())
        .first()
    )
    reminder_member = (
        Member.query.filter_by(id=latest_reminder.member_id).first()
        if latest_reminder
        else None
    )
    icebreaker_answers = IcebreakerAnswer.query.filter_by(
        workspace_id=workspace,
        day=today,
        prompt_id=prompt_id,
    ).order_by(IcebreakerAnswer.updated_at, IcebreakerAnswer.id).all()
    icebreaker_member_names = {
        member.id: member.name
        for member in Member.query.filter(
            Member.workspace_id == workspace,
            Member.id.in_([answer.member_id for answer in icebreaker_answers]),
        ).all()
    } if icebreaker_answers else {}

    return jsonify(
        now=now_ms(),
        project=project.to_dict(),
        members=[m.to_dict() for m in members],
        duties=duties,
        dutyDefs=DUTY_DEFS,
        agenda=[
            a.to_dict()
            for a in AgendaItem.query.filter_by(workspace_id=workspace)
            .order_by(AgendaItem.sort, AgendaItem.id)
        ],
        notes=[
            n.to_dict()
            for n in MeetingNote.query.filter_by(workspace_id=workspace)
            .order_by(MeetingNote.ts)
        ],
        items=[i.to_dict() for i in items],
        dict=build_dict(items),
        loads=loads,
        alerts=build_alerts(members, duties, items, loads),
        suggestions=suggestions,
        aiEnabled=bool(current_app.config.get("ANTHROPIC_API_KEY")),
        latestReminder=(
            {
                "name": reminder_member.name if reminder_member else "チームメンバー",
                "text": HEALTH_REMINDERS.get(
                    latest_reminder.reminder_type,
                    HEALTH_REMINDERS["check_in"],
                ),
                "createdAt": latest_reminder.created_at,
            }
            if latest_reminder
            else None
        ),
        icebreaker={
            "day": today,
            "promptId": prompt_id,
            "prompt": prompt,
            "answers": [
                {
                    "name": icebreaker_member_names.get(
                        answer.member_id,
                        "チームメンバー",
                    ),
                    "response": answer.response,
                    "isSelf": answer.user_id == session.get("user_id"),
                    "updatedAt": answer.updated_at,
                }
                for answer in icebreaker_answers
            ],
        },
    )


@bp.post("/reset")
def reset_data():
    workspace = current_workspace_id()
    if workspace is None:
        reset()
    else:
        for model in (Item, MeetingNote, AgendaItem, Duty):
            model.query.filter_by(workspace_id=workspace).delete()
        project = Project.query.filter_by(workspace_id=workspace).first()
        if project:
            project.meet_start = None
        db.session.commit()
    return jsonify(ok=True)
