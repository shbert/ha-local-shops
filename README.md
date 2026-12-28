# Local Shops for Home Assistant

A Home Assistant integration for keeping track of locally relevant shops whose
opening hours, vacations, special openings, and operational notices are
scattered across websites, social media, local press, and physical signs — plus
the city events that affect them.

Everything lives inside Home Assistant: no external backend, no cloud account.
Sources are checked deterministically on a schedule; AI is optional and invoked
only for changed, unstructured content. Dated opening-hour notices that a
shop's own page literally proves are applied and announced; everything else
goes through an explicit review inbox before it touches your data.

> The user interface is currently German-first.

## Features

- **Sidebar dashboard** (self-registered, mobile-first) with overview, shop
  directory, calendar, review inbox, and management views.
- **Time-aware shop status** from weekly schedules, dated exceptions, seasonal
  market hours, and parent/tenant dependencies (e.g. a shop inside a market).
- **Opening-hour notices**: every shop website is searched for vacation,
  holiday, and special-opening notices, including dialogs rendered by
  JavaScript. Local news feeds and city pages can be watched for tracked shops.
- **Public holidays** for all German states (optional): shops are closed, a
  weekly market moves to the preceding working day, Christmas Eve ends at 14:00.
- **Review-first data flow**: photo uploads, first-party website changes,
  structured (Schema.org) and unstructured city event pages all produce
  deduplicated inbox proposals that require explicit accept/reject, with undo.
- **Cost-aware monitoring**: deterministic text baselines and change excerpts
  first; Home Assistant AI Task is only called after a real change.
- **Native entities**: shop status sensors with `exception_today` and
  `exception_text` (deviations of the next eight days), a combined read-only calendar,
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
iCalendar URL for city events, the holiday region, and the source refresh
interval. A new
installation starts with an empty city profile: create shops manually, let the
guided AI dialogs draft them, or import a city profile exported from another
Local Shops installation (dashboard → Verwalten → Stadtprofil).

## Opening-hour notices

Attach a shop's website in the dashboard. When its opening-hour wording
changes, two independent AI Task runs extract dated exceptions. An entry is
only applied if its quote and date literally occur in the page text and both
runs agree or complement each other; doubtful ones wait in the inbox. Entries
made by a person always win, and a removed finding does not come back. Unchanged
pages are looked at again once a week.

Every finding fires the event `local_shops_notice`, for example to notify a
phone:

```yaml
triggers:
  - trigger: event
    event_type: local_shops_notice
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "{{ 'Opening hours updated' if trigger.event.data.applied else 'Please review opening hours' }}"
      message: "{{ trigger.event.data.message }}"
```

Sites that decline automated requests (HTTP 403 or 429) are respected: the
integration identifies itself honestly, pauses one day, doubles the pause up to
two weeks while the refusal lasts, and afterwards asks at most once a day.

News feeds are added through the API:
`POST /api/local_shops/city-sources` with `name`, `url`, and
`"monitor": "region_notices"`. Pages behind a login (Instagram, Facebook) cannot
be read; upload a screenshot in the inbox instead.

## Data safety principles

- Facts are never deleted because a source became unreachable or its content
  vanished; fetch failures are health states, not evidence.
- Only dated notices literally proven by a source are activated automatically,
  always with an announcement and undo. All other proposals need review.
- Evidence images are stored privately inside Home Assistant with SHA-256
  duplicate detection.
- Diagnostics redact private URLs.

## License

MIT
