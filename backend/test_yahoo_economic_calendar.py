from datetime import date

from application.clients.yahoo_economic_calendar import YahooEconomicCalendarClient


YAHOO_TABLE_HTML = """
<html>
  <body>
    <table>
      <thead>
        <tr>
          <th>Event</th><th>Country</th><th>Event Time</th><th>For</th>
          <th>Actual</th><th>Market Expectation</th><th>Prior to This</th><th>Revised from</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>Interest Rate Decision*</td><td>US</td><td>2:00 PM UTC</td><td>-</td>
          <td>-</td><td>5.25</td><td>5.25</td><td>-</td>
        </tr>
        <tr>
          <td>Consumer Price Index YY</td><td>DE</td><td>6:00 UTC</td><td>Jun</td>
          <td>-</td><td>2.1</td><td>2.0</td><td>-</td>
        </tr>
      </tbody>
    </table>
  </body>
</html>
"""


def test_parse_yahoo_economic_calendar_table():
    events, recognized, displayed_day = YahooEconomicCalendarClient.parse_page(
        YAHOO_TABLE_HTML,
        date(2026, 7, 19),
        "https://finance.yahoo.com/calendar/economic?day=2026-07-19",
    )

    assert recognized is True
    assert displayed_day == date(2026, 7, 19)
    assert len(events) == 2
    assert events[0]["title"] == "Interest Rate Decision"
    assert events[0]["country"] == "US"
    assert events[0]["event_date"] == "2026-07-19T14:00:00+00:00"
    assert events[0]["is_high_impact"] is True
    assert events[0]["is_policy_meeting"] is True
    assert events[0]["importance_tier"] == "critical"
    assert events[1]["is_policy_meeting"] is False
    assert events[1]["importance_tier"] is None


def test_parse_yahoo_no_events_page():
    events, recognized, displayed_day = YahooEconomicCalendarClient.parse_page(
        "<html><body>No economic events found.</body></html>",
        date(2026, 7, 19),
    )

    assert recognized is True
    assert displayed_day == date(2026, 7, 19)
    assert events == []


def test_parse_yahoo_uses_displayed_day_instead_of_requested_day():
    html = YAHOO_TABLE_HTML.replace(
        "<table>",
        "<section><h2>Economic Events On Sat, Jul 18</h2><table>",
    ).replace("</table>", "</table></section>")

    events, recognized, displayed_day = YahooEconomicCalendarClient.parse_page(
        html,
        date(2026, 7, 19),
    )

    assert recognized is True
    assert displayed_day == date(2026, 7, 18)
    assert events[0]["event_date"] == "2026-07-18T14:00:00+00:00"


def test_parse_yahoo_supports_day_first_locale_heading():
    html = YAHOO_TABLE_HTML.replace(
        "<table>",
        "<section><h2>Economic events On Sat, 18 July</h2><table>",
    ).replace("</table>", "</table></section>")

    events, recognized, displayed_day = YahooEconomicCalendarClient.parse_page(
        html,
        date(2026, 7, 20),
    )

    assert recognized is True
    assert displayed_day == date(2026, 7, 18)
    assert events[0]["event_date"] == "2026-07-18T14:00:00+00:00"


def test_parse_yahoo_supports_heading_without_comma():
    html = YAHOO_TABLE_HTML.replace(
        "<table>",
        "<section><h2>Economic events On Sat 18 Jul</h2><table>",
    ).replace("</table>", "</table></section>")

    events, recognized, displayed_day = YahooEconomicCalendarClient.parse_page(
        html,
        date(2026, 7, 20),
    )

    assert recognized is True
    assert displayed_day == date(2026, 7, 18)
    assert events[0]["event_date"] == "2026-07-18T14:00:00+00:00"


def test_parse_yahoo_recognises_central_bank_policy_communications():
    html = YAHOO_TABLE_HTML.replace(
        "Interest Rate Decision*",
        "Fed Chair Remarks*",
    )

    events, recognized, _ = YahooEconomicCalendarClient.parse_page(
        html,
        date(2026, 7, 19),
    )

    assert recognized is True
    assert events[0]["is_policy_meeting"] is True
    assert events[0]["importance_tier"] == "medium"
