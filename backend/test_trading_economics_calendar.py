from datetime import date

from application.clients.trading_economics_calendar import TradingEconomicsCalendarClient


TRADING_ECONOMICS_HTML = """
<html>
  <body>
    <table id="calendar">
      <tr data-id="393890" data-country="euro area" data-event="ecb interest rate decision">
        <td class="2026-07-23">
          <span class="event-1 calendar-date-3">12:15 PM</span>
        </td>
        <td><span class="calendar-iso">EA</span></td>
        <td><a class="calendar-event" href="/euro-area/interest-rate">ECB Interest Rate Decision</a></td>
      </tr>
      <tr data-id="393891" data-country="euro area" data-event="inflation rate">
        <td class="2026-07-24">
          <span class="event-2 calendar-date-2">10:00 AM</span>
        </td>
        <td><span class="calendar-iso">EA</span></td>
        <td><a class="calendar-event" href="/euro-area/inflation-cpi">Inflation Rate YoY</a></td>
      </tr>
      <tr data-id="393892" data-country="euro area" data-event="ecb meeting minutes">
        <td class="2026-08-01">
          <span class="event-3 calendar-date-2">11:30 AM</span>
        </td>
        <td><span class="calendar-iso">EA</span></td>
        <td><a class="calendar-event" href="/euro-area/interest-rate">ECB Meeting Minutes</a></td>
      </tr>
    </table>
  </body>
</html>
"""


def test_parse_trading_economics_policy_events():
    events = TradingEconomicsCalendarClient.parse_page(
        TRADING_ECONOMICS_HTML,
        date(2026, 7, 19),
        date(2026, 7, 29),
        ("DE", "FR", "IT"),
        "https://tradingeconomics.com/euro-area/calendar",
    )

    assert len(events) == 1
    event = events[0]
    assert event["title"] == "ECB Interest Rate Decision"
    assert event["country"] == "EU"
    assert event["affected_countries"] == ["DE", "FR", "IT"]
    assert event["event_date"] == "2026-07-23T12:15:00+00:00"
    assert event["importance_tier"] == "critical"
    assert event["is_policy_meeting"] is True


def test_parse_trading_economics_loan_prime_rate():
    html = TRADING_ECONOMICS_HTML.replace(
        "ECB Interest Rate Decision",
        "Loan Prime Rate 1Y",
    ).replace("euro area", "china")

    events = TradingEconomicsCalendarClient.parse_page(
        html,
        date(2026, 7, 19),
        date(2026, 7, 29),
        ("CN",),
        "https://tradingeconomics.com/china/calendar",
    )

    assert len(events) == 1
    assert events[0]["country"] == "CN"
    assert events[0]["importance_tier"] == "critical"


def test_parse_trading_economics_includes_policy_speeches_and_opinion_summaries():
    html = TRADING_ECONOMICS_HTML.replace(
        "ECB Interest Rate Decision",
        "Fed Barkin Speech",
    ).replace(
        "ECB Meeting Minutes",
        "BoJ Summary of Opinions",
    ).replace("2026-08-01", "2026-07-25")

    events = TradingEconomicsCalendarClient.parse_page(
        html,
        date(2026, 7, 19),
        date(2026, 7, 29),
        ("US",),
        "https://tradingeconomics.com/united-states/calendar",
    )

    assert [event["title"] for event in events] == [
        "Fed Barkin Speech",
        "BoJ Summary of Opinions",
    ]
    assert all(event["importance_tier"] == "medium" for event in events)
