# Local Shops for Home Assistant

A Home Assistant integration for keeping track of locally relevant shops whose
opening hours, vacations, special openings, and operational notices are
scattered across websites, social media, local press, and physical signs — plus
the city events that affect them.

Everything lives inside Home Assistant: no external backend, no cloud account.
Sources are checked deterministically on a schedule; AI is optional, invoked
only for changed, unstructured content, and every AI or crawler result goes
through an explicit review inbox before it touches your data.

> The user interface is currently German-first.

## Features

- **Sidebar dashboard** (self-registered, mobile-first) with overview, shop
  directory, calendar, review inbox, and management views.
- **Time-aware shop status** from weekly schedules, dated exceptions, seasonal
  market hours, and parent/tenant dependencies (e.g. a shop inside a market).
- **Review-first data flow**: photo uploads, first-party website changes,
  structured (Schema.org) and unstructured city event pages all produce
  deduplicated inbox proposals that require explicit accept/reject, with undo.
- **Cost-aware monitoring**: deterministic text baselines and change excerpts
  first; Home Assistant AI Task is only called after a real change.
- **Native entities**: shop status sensors, a combined read-only calendar,
  a manual refresh button, and privacy-aware diagnostics.
- **Optional private iCalendar feed** (read-only) for city events.
- **Portable city profiles**: export your reviewed dataset and import it into
  another installation.

## Requirements

- Home Assistant 2026.8 or newer.
- Optional, for AI-assisted proposals: any integration that provides an
  `ai_task` entity (e.g. OpenAI Conversation, Google Generative AI) with a
  preferred AI Task entity configured. Everything else works without AI.

## Installation

### HACS (recommended)

1. HACS → Custom repositories → add `shbert/ha-local-shops` as an
   *Integration*.
2. Install **Local Shops** and restart Home Assistant.
3. Add **Local Shops** under **Settings → Devices & services**.

### Manual

Copy `custom_components/local_shops` into your Home Assistant `config`
directory, restart, and add the integration from Devices & services.

## Setup

The config flow asks for the city name, an optional private read-only
iCalendar URL for city events, and the source refresh interval. A new
installation starts with an empty city profile: create shops manually, let the
guided AI dialogs draft them, or import a city profile exported from another
Local Shops installation (dashboard → Verwalten → Stadtprofil).

## Data safety principles

- Facts are never deleted because a source became unreachable or its content
  vanished; fetch failures are health states, not evidence.
- Nothing a crawler or model proposes is activated without review.
- Evidence images are stored privately inside Home Assistant with SHA-256
  duplicate detection.
- Diagnostics redact private URLs.

## License

MIT
