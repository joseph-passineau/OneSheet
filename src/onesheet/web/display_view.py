"""Turn an engine state into the worded display view."""

from __future__ import annotations

from dataclasses import dataclass, replace

from pydantic import BaseModel

from onesheet.display_content import (
    SETUP_CODE_LINE,
    SETUP_HEADING,
    SETUP_OTHER_DEVICE_LINE,
    SETUP_PHONE_CODE_LINE,
    SETUP_PHONE_HEADING,
    DisplayContent,
    DisplayState,
    setup_content,
)
from onesheet.display_content import Notice as ContentNotice
from onesheet.engine import EngineState
from onesheet.idle_content import ADDRESS_PLACEHOLDER
from onesheet.settings import Rotation
from onesheet.web.view_parts import PosterUrl

DISPLAY_POSTER_SIZE = "original"
NO_NETWORK_MARQUEE = "Stand by"
NO_NETWORK_HEADING = "No network connection"
NO_NETWORK_LINES = (
    "Check that your Wi-Fi is working.",
    "If its name or password is wrong, connect this Raspberry Pi to your router with a cable.",
)
NO_NETWORK_MESSAGE = "Trying again every few seconds"
CODE_GROUP_DIGITS = 3


class DisplayPoster(BaseModel):
    id: str
    url: str
    title: str


class NoticeLine(BaseModel):
    text: str
    address: str | None = None
    code: str | None = None


class DisplayNotice(BaseModel):
    heading: str
    lines: list[NoticeLine]


class DisplayAsk(BaseModel):
    question: str
    detail: str


@dataclass(frozen=True)
class DisplaySetup:
    """Whether the first setup is done and whether a phone is waiting."""

    done: bool = True
    phone_present: bool = False


class DisplayView(BaseModel):
    state: DisplayState
    marquee: str
    poster: DisplayPoster | None
    facts: list[tuple[str, str]]
    progress: int | None
    message: str | None
    notice: DisplayNotice | None
    ask: DisplayAsk | None = None
    companion_address: str | None
    show_code: bool
    shift: bool = True
    dimmed: bool = False
    rotation: Rotation = Rotation.NONE
    version: str = ""


def _notice_from_content(notice: ContentNotice, companion_address: str | None) -> DisplayNotice:
    lines: list[NoticeLine] = []
    for index, line in enumerate(notice.lines):
        address = (
            companion_address
            if notice.show_code and companion_address is not None and index == len(notice.lines) - 1
            else None
        )
        lines.append(NoticeLine(text=line, address=address))
    return DisplayNotice(heading=notice.heading, lines=lines)


def grouped_code(number: str) -> str:
    """Return the pairing number in two groups, as shown on the display."""
    return f"{number[:CODE_GROUP_DIGITS]} {number[CODE_GROUP_DIGITS:]}"


def add_setup_pairing_line(
    view: DisplayView,
    *,
    setup_done: bool,
    local: bool,
    number: str,
) -> DisplayView:
    """Return the view with the setup pairing line meant for this display."""
    if setup_done or view.notice is None:
        return view
    heading = view.notice.heading
    if heading == SETUP_HEADING:
        text = SETUP_CODE_LINE
    elif heading == SETUP_PHONE_HEADING:
        text = SETUP_PHONE_CODE_LINE
    else:
        return view
    if not local:
        line = NoticeLine(text=SETUP_OTHER_DEVICE_LINE)
    else:
        line = NoticeLine(text=text, code=grouped_code(number))
    notice = view.notice.model_copy(update={"lines": [*view.notice.lines, line]})
    return view.model_copy(update={"notice": notice})


def _no_network_view(content: DisplayContent) -> DisplayView:
    return DisplayView(
        state=DisplayState.NOTICE,
        marquee=NO_NETWORK_MARQUEE,
        poster=None,
        facts=[],
        progress=None,
        message=NO_NETWORK_MESSAGE,
        notice=DisplayNotice(
            heading=NO_NETWORK_HEADING,
            lines=[NoticeLine(text=line) for line in NO_NETWORK_LINES],
        ),
        companion_address=None,
        show_code=False,
        shift=content.shift,
        dimmed=content.dimmed,
    )


def build_display_view(
    state: EngineState,
    poster_url: PosterUrl,
    companion_address: str | None,
    rotation: Rotation = Rotation.NONE,
    setup: DisplaySetup = DisplaySetup(),
) -> DisplayView:
    """Build the display view, replacing a code notice when there is no address."""
    content = state.content
    if not setup.done:
        if companion_address is None:
            return _no_network_view(state.content).model_copy(update={"rotation": rotation})
        content = replace(
            setup_content(setup.phone_present),
            shift=state.content.shift,
            dimmed=state.content.dimmed,
        )
    elif content.notice is not None and content.notice.show_code and companion_address is None:
        return _no_network_view(content).model_copy(update={"rotation": rotation})
    poster = None
    if content.poster is not None:
        poster = DisplayPoster(
            id=content.poster_id or "",
            url=poster_url(content.poster.path, DISPLAY_POSTER_SIZE),
            title=content.poster.title,
        )
    notice = None
    show_code = False
    if content.notice is not None:
        show_code = content.notice.show_code
        notice = _notice_from_content(content.notice, companion_address)
    ask = None
    facts = content.facts
    if content.ask is not None and companion_address is not None:
        ask = DisplayAsk(
            question=content.ask.question,
            detail=content.ask.detail.replace(ADDRESS_PLACEHOLDER, companion_address),
        )
        facts = []
    return DisplayView(
        state=content.state,
        marquee=content.marquee,
        poster=poster,
        facts=facts,
        progress=content.progress,
        message=content.message,
        notice=notice,
        ask=ask,
        companion_address=companion_address,
        show_code=show_code,
        shift=content.shift,
        dimmed=content.dimmed,
        rotation=rotation,
    )
