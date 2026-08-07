import { describe, expect, it } from 'vitest';
import {
  MEETING_IMPORTANCE_MULTIPLIERS,
  TOP_TEN_ECONOMY_CODES,
  calculateGovernmentImportance,
  calculateMeetingTimeProximity,
  classifyMeetingImportance,
  getGovernmentCalendarRange,
  isPolicyMeetingEvent,
} from '../governmentImportance';

const REFERENCE_DATE = new Date(2026, 6, 19, 10, 0, 0);

function meeting(country, eventDate, overrides = {}) {
  return {
    country,
    event_date: `${eventDate}T08:30:00Z`,
    title: 'Interest Rate Decision',
    importance: 'high',
    ...overrides,
  };
}

describe('calculateGovernmentImportance', () => {
  it('keeps government importance at 1 when there are no qualifying meetings', () => {
    const result = calculateGovernmentImportance([], { symbol: 'BTC' }, { referenceDate: REFERENCE_DATE });

    expect(result.importance).toBe(1);
    expect(result.components.qualifyingCountryCount).toBe(0);
    expect(result.components.mode).toBe('default_no_qualifying_meetings');
  });

  it('counts each top-ten economy at most once and gives today more weight than tomorrow', () => {
    const result = calculateGovernmentImportance(
      [
        meeting('US', '2026-07-19'),
        meeting('United States', '2026-07-20'),
        meeting('DE', '2026-07-20'),
      ],
      { symbol: 'BTC' },
      { referenceDate: REFERENCE_DATE }
    );

    expect(result.components.qualifyingCountryCount).toBe(2);
    expect(result.components.todayCountryCount).toBe(1);
    expect(result.components.tomorrowCountryCount).toBe(1);
    expect(result.components.weightedCountryCount).toBeCloseTo(
      3 + 3 * calculateMeetingTimeProximity(1),
      8
    );
    expect(result.components.countryImportance).toBeCloseTo(0.2, 8);
    expect(result.components.weightedContribution).toBeCloseTo(0.5381101578, 8);
    expect(result.components.upcomingMeetings).toHaveLength(3);
    expect(result.components.upcomingMeetings.filter((event) => event.selectedForWeighting)).toHaveLength(2);
    expect(result.components.upcomingMeetings[0]).toMatchObject({
      country: 'US',
      countryName: 'United States',
      eventDate: '2026-07-19',
      dayOffset: 0,
      selectedForWeighting: true,
    });
    expect(result.importance).toBeCloseTo(1.5381101578, 8);
  });

  it('ignores non-top-ten countries, non-meeting releases, and past dates', () => {
    const result = calculateGovernmentImportance(
      [
        meeting('AU', '2026-07-19'),
        meeting('US', '2026-07-19', { title: 'Consumer Price Index' }),
        meeting('CN', '2026-07-18'),
      ],
      null,
      { referenceDate: REFERENCE_DATE }
    );

    expect(result.importance).toBe(1);
    expect(result.components.qualifyingEventCount).toBe(0);
  });

  it('reaches the 2.0 cap when all ten economies have a high-impact meeting today', () => {
    const events = TOP_TEN_ECONOMY_CODES.map((country) => meeting(country, '2026-07-19'));
    const result = calculateGovernmentImportance(events, null, { referenceDate: REFERENCE_DATE });

    expect(result.components.qualifyingCountryCount).toBe(10);
    expect(result.importance).toBe(2);
  });

  it('uses a continuous decay curve for 1, 3, 7, and 10 days', () => {
    const scores = [1, 3, 7, 10].map((days) => {
      const eventDate = new Date(REFERENCE_DATE);
      eventDate.setDate(eventDate.getDate() + days);
      const dateKey = eventDate.toISOString().slice(0, 10);
      return calculateGovernmentImportance(
        [meeting('US', dateKey)],
        null,
        { referenceDate: REFERENCE_DATE }
      ).importance;
    });

    expect(scores[0]).toBeCloseTo(1.2381101578, 8);
    expect(scores[1]).toBeCloseTo(1.15, 8);
    expect(scores[2]).toBeCloseTo(1.0595275394, 8);
    expect(scores[3]).toBeCloseTo(1.0297637697, 8);
    expect(scores[0]).toBeGreaterThan(scores[1]);
    expect(scores[1]).toBeGreaterThan(scores[2]);
    expect(scores[2]).toBeGreaterThan(scores[3]);
  });

  it('limits the operational schedule and weight calculation to the 10-day window', () => {
    const result = calculateGovernmentImportance(
      [
        meeting('US', '2026-07-29'),
        meeting('DE', '2026-07-30'),
      ],
      null,
      { referenceDate: REFERENCE_DATE }
    );

    expect(result.components.calendarStartDate).toBe('2026-07-19');
    expect(result.components.calendarEndDate).toBe('2026-07-29');
    expect(result.components.upcomingMeetings).toHaveLength(1);
    expect(result.components.upcomingMeetings[0].country).toBe('US');
  });

  it('applies a shared ECB meeting to the monitored euro-area top-ten economies once in the schedule', () => {
    const result = calculateGovernmentImportance(
      [meeting('EU', '2026-07-23', {
        event_id: 'ecb-rate-decision',
        title: 'ECB Interest Rate Decision',
        affected_countries: ['DE', 'FR', 'IT'],
        importance_tier: 'critical',
      })],
      null,
      { referenceDate: REFERENCE_DATE }
    );

    expect(result.components.qualifyingEventCount).toBe(1);
    expect(result.components.qualifyingCountryCount).toBe(3);
    expect(result.components.upcomingMeetings).toHaveLength(1);
    expect(result.components.upcomingMeetings[0].selectedCountryCodes).toEqual(['DE', 'FR', 'IT']);
    expect(result.importance).toBeCloseTo(
      1 + (3 * 3 * calculateMeetingTimeProximity(4)) / 10,
      8
    );
  });

  it('makes a nearer, more important meeting contribute more strongly', () => {
    const tiers = [
      ['critical', 'Interest Rate Decision'],
      ['high', 'FOMC Monetary Policy Meeting'],
      ['medium', 'FOMC Meeting Minutes'],
      ['low', 'Government Economic Meeting'],
    ];
    const scores = Object.fromEntries(tiers.map(([tier, title]) => [
      tier,
      calculateGovernmentImportance(
        [meeting('US', '2026-07-19', { title, importance: undefined })],
        null,
        { referenceDate: REFERENCE_DATE }
      ).importance,
    ]));

    expect(scores.critical).toBeGreaterThan(scores.high);
    expect(scores.high).toBeGreaterThan(scores.medium);
    expect(scores.medium).toBeGreaterThan(scores.low);
    expect(MEETING_IMPORTANCE_MULTIPLIERS).toEqual({
      critical: 3,
      high: 1.75,
      medium: 1,
      low: 0.4,
    });
  });
});

describe('government calendar helpers', () => {
  it('builds a local 10-day calendar horizon', () => {
    expect(getGovernmentCalendarRange(REFERENCE_DATE)).toEqual({
      startDate: '2026-07-19',
      endDate: '2026-07-29',
    });
  });

  it('recognises policy meetings but not ordinary data releases', () => {
    expect(isPolicyMeetingEvent({ title: 'FOMC Monetary Policy Meeting' })).toBe(true);
    expect(isPolicyMeetingEvent({ title: 'Fed Barkin Speech' })).toBe(true);
    expect(isPolicyMeetingEvent({ title: 'BoJ Summary of Opinions' })).toBe(true);
    expect(isPolicyMeetingEvent({ title: 'Consumer Price Index YoY' })).toBe(false);
  });

  it('classifies meeting importance from explicit tiers and event titles', () => {
    expect(classifyMeetingImportance({ importance_tier: 'critical', title: 'Meeting' })).toBe('critical');
    expect(classifyMeetingImportance({ title: 'Interest Rate Decision' })).toBe('critical');
    expect(classifyMeetingImportance({ title: 'FOMC Monetary Policy Meeting' })).toBe('high');
    expect(classifyMeetingImportance({ title: 'FOMC Meeting Minutes' })).toBe('medium');
    expect(classifyMeetingImportance({ title: 'Fed Barkin Speech' })).toBe('medium');
    expect(classifyMeetingImportance({ title: 'BoJ Summary of Opinions' })).toBe('medium');
    expect(classifyMeetingImportance({ title: 'Government Economic Meeting' })).toBe('low');
  });

  it('approaches zero as a meeting moves farther away', () => {
    expect(calculateMeetingTimeProximity(1)).toBeCloseTo(0.7937005260, 8);
    expect(calculateMeetingTimeProximity(3)).toBeCloseTo(0.5, 8);
    expect(calculateMeetingTimeProximity(10)).toBeCloseTo(0.0992125657, 8);
    expect(calculateMeetingTimeProximity(100)).toBeLessThan(1e-9);
  });
});
