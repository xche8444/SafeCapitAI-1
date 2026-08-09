// World Bank 2024 nominal GDP (current US$) top ten economies.
// Source: https://data.worldbank.org/indicator/NY.GDP.MKTP.CD
export const TOP_TEN_ECONOMY_CODES = [
  'US',
  'CN',
  'DE',
  'JP',
  'IN',
  'GB',
  'FR',
  'IT',
  'CA',
  'BR',
];

export const TOP_TEN_ECONOMY_NAMES = {
  US: 'United States',
  CN: 'China',
  DE: 'Germany',
  JP: 'Japan',
  IN: 'India',
  GB: 'United Kingdom',
  FR: 'France',
  IT: 'Italy',
  CA: 'Canada',
  BR: 'Brazil',
};

export const GOVERNMENT_CALENDAR_HORIZON_DAYS = 10;
export const GOVERNMENT_TIME_DECAY_HALF_LIFE_DAYS = 3;

export const MEETING_IMPORTANCE_MULTIPLIERS = {
  critical: 3.0,
  high: 1.75,
  medium: 1.0,
  low: 0.4,
};

const TOP_TEN_ECONOMY_SET = new Set(TOP_TEN_ECONOMY_CODES);

const COUNTRY_ALIASES = {
  US: 'US',
  USA: 'US',
  'UNITED STATES': 'US',
  CN: 'CN',
  CHN: 'CN',
  CHINA: 'CN',
  DE: 'DE',
  DEU: 'DE',
  GERMANY: 'DE',
  JP: 'JP',
  JPN: 'JP',
  JAPAN: 'JP',
  IN: 'IN',
  IND: 'IN',
  INDIA: 'IN',
  GB: 'GB',
  UK: 'GB',
  GBR: 'GB',
  'UNITED KINGDOM': 'GB',
  FR: 'FR',
  FRA: 'FR',
  FRANCE: 'FR',
  IT: 'IT',
  ITA: 'IT',
  ITALY: 'IT',
  CA: 'CA',
  CAN: 'CA',
  CANADA: 'CA',
  BR: 'BR',
  BRA: 'BR',
  BRAZIL: 'BR',
};

const POLICY_MEETING_PATTERNS = [
  /\bmeeting\b/i,
  /\binterest rate decision\b/i,
  /\brate decision\b/i,
  /\bpolicy rate\b/i,
  /\bcash rate\b/i,
  /\bbank rate\b/i,
  /\bloan prime rate\b/i,
  /\b(?:reverse )?repo rate\b/i,
  /\brefinancing rate\b/i,
  /\bdeposit facility rate\b/i,
  /\bfederal funds (?:target )?rate\b/i,
  /\bmonetary policy\b/i,
  /\bfomc\b/i,
  /\bmpc\b/i,
  /\bcentral bank\b/i,
  /\bsummary of opinions\b/i,
  /\bpolicy (?:statement|report)\b/i,
  /\b(?:fed|ecb|boj|pboc|rbi|boc|bcb)\b.*\b(?:rate|minutes|decision|speech|remarks|testimony|hearing|press conference|meeting|summary)\b/i,
  /\b(?:speech|remarks|testimony|hearing|press conference|minutes|meeting|summary)\b.*\b(?:fed|ecb|boj|pboc|rbi|boc|bcb)\b/i,
  /\b(?:rate|policy)\b.*\bminutes\b/i,
];

const CRITICAL_MEETING_PATTERNS = [
  /\bemergency\b/i,
  /\binterest rate decision\b/i,
  /\brate decision\b/i,
  /\bpolicy rate\b/i,
  /\bcash rate\b/i,
  /\bbank rate\b/i,
  /\bloan prime rate\b/i,
  /\b(?:reverse )?repo rate\b/i,
  /\brefinancing rate\b/i,
  /\bdeposit facility rate\b/i,
  /\bfederal funds (?:target )?rate\b/i,
];

const MEDIUM_MEETING_PATTERNS = [
  /\bminutes\b/i,
  /\bpress conference\b/i,
  /\btestimony\b/i,
  /\bhearing\b/i,
  /\bspeech\b/i,
  /\bremarks\b/i,
  /\bsummary of opinions\b/i,
  /\bpolicy (?:statement|report)\b/i,
];

const HIGH_MEETING_PATTERNS = [
  /\bfomc\b/i,
  /\bmpc\b/i,
  /\bmonetary policy\b/i,
  /\bcentral bank\b/i,
  /\b(?:fed|ecb|boj|pboc|rbi|boc|bcb)\b/i,
];

function clampImportance(value) {
  if (!Number.isFinite(value)) return 1;
  return Math.min(2, Math.max(1, value));
}

function localDateKey(value) {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const year = date.getFullYear();
  const month = `${date.getMonth() + 1}`.padStart(2, '0');
  const day = `${date.getDate()}`.padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function eventDateKey(event) {
  const raw = event?.event_date ?? event?.eventDate ?? event?.date ?? event?.timestamp;
  if (typeof raw === 'string') {
    const matched = raw.match(/^(\d{4}-\d{2}-\d{2})/);
    if (matched) return matched[1];
  }
  return localDateKey(raw);
}

function dateKeyOrdinal(dateKey) {
  const matched = `${dateKey || ''}`.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!matched) return null;
  return Date.UTC(Number(matched[1]), Number(matched[2]) - 1, Number(matched[3])) / 86400000;
}

function normalizeCountryCode(value) {
  const normalized = `${value || ''}`.trim().toUpperCase();
  return COUNTRY_ALIASES[normalized] || normalized;
}

function eventCountryCodes(event) {
  const affected = event?.affected_countries ?? event?.affectedCountries;
  const values = Array.isArray(affected) && affected.length > 0
    ? affected
    : [event?.country ?? event?.country_code ?? event?.countryCode];
  return [...new Set(values.map(normalizeCountryCode))]
    .filter((country) => TOP_TEN_ECONOMY_SET.has(country));
}

function eventTitle(event) {
  return `${event?.title ?? event?.event ?? event?.event_title ?? event?.eventName ?? ''}`.trim();
}

function normalizeMeetingTier(value) {
  const normalized = `${value || ''}`.trim().toLowerCase();
  if (['critical', 'very_high', 'very high', '4'].includes(normalized)) return 'critical';
  if (['high', 'major', '3'].includes(normalized)) return 'high';
  if (['medium', 'moderate', '2'].includes(normalized)) return 'medium';
  if (['low', 'minor', '1'].includes(normalized)) return 'low';
  return '';
}

export function classifyMeetingImportance(event) {
  const explicitTier = normalizeMeetingTier(
    event?.importance_tier ?? event?.importanceTier ?? event?.meeting_importance
  );
  if (explicitTier) return explicitTier;

  const title = eventTitle(event);
  if (CRITICAL_MEETING_PATTERNS.some((pattern) => pattern.test(title))) return 'critical';
  if (MEDIUM_MEETING_PATTERNS.some((pattern) => pattern.test(title))) return 'medium';
  if (HIGH_MEETING_PATTERNS.some((pattern) => pattern.test(title))) return 'high';

  const providerTier = normalizeMeetingTier(event?.importance ?? event?.impact);
  if (providerTier) return providerTier;
  return 'low';
}

export function isPolicyMeetingEvent(event) {
  if (event?.is_policy_meeting === true || event?.isPolicyMeeting === true) return true;
  const title = eventTitle(event);
  return Boolean(title) && POLICY_MEETING_PATTERNS.some((pattern) => pattern.test(title));
}

export function calculateMeetingTimeProximity(daysUntilEvent) {
  if (!Number.isFinite(daysUntilEvent) || daysUntilEvent < 0) return 0;
  // A three-day half-life keeps the curve continuous: day 3 contributes 50%,
  // day 6 contributes 25%, and increasingly distant meetings approach zero.
  return 2 ** (-daysUntilEvent / GOVERNMENT_TIME_DECAY_HALF_LIFE_DAYS);
}

function eventImpact(event) {
  const tier = classifyMeetingImportance(event);
  return {
    tier,
    multiplier: MEETING_IMPORTANCE_MULTIPLIERS[tier],
  };
}

export function getGovernmentCalendarRange(referenceDate = new Date()) {
  const start = referenceDate instanceof Date ? new Date(referenceDate) : new Date(referenceDate);
  if (Number.isNaN(start.getTime())) {
    return getGovernmentCalendarRange(new Date());
  }
  const end = new Date(start);
  end.setDate(end.getDate() + GOVERNMENT_CALENDAR_HORIZON_DAYS);
  return {
    startDate: localDateKey(start),
    endDate: localDateKey(end),
  };
}

export function calculateGovernmentImportance(
  calendarEvents,
  asset,
  {
    referenceDate = new Date(),
    provider = 'Yahoo Finance',
    fallbackReason = null,
    calendarStatus = null,
    coverageComplete = null,
    providerDiagnostics = null,
    sourceUrls = [],
    fetchedEventCount = null,
    unfilteredEventCount = null,
  } = {}
) {
  const events = Array.isArray(calendarEvents) ? calendarEvents : [];
  const referenceKey = localDateKey(referenceDate);
  const referenceOrdinal = dateKeyOrdinal(referenceKey);
  const perCountry = new Map();
  const qualifyingEvents = [];

  if (referenceOrdinal !== null) {
    events.forEach((event, eventIndex) => {
      const countries = eventCountryCodes(event);
      if (countries.length === 0 || !isPolicyMeetingEvent(event)) return;

      const eventDate = eventDateKey(event);
      const eventOrdinal = dateKeyOrdinal(eventDate);
      if (eventOrdinal === null) return;
      const dayOffset = eventOrdinal - referenceOrdinal;
      if (dayOffset < 0 || dayOffset > GOVERNMENT_CALENDAR_HORIZON_DAYS) return;

      const timeProximity = calculateMeetingTimeProximity(dayOffset);
      const impact = eventImpact(event);
      const contribution = impact.multiplier * timeProximity;
      const title = eventTitle(event);
      const eventKey = `${event?.event_id || event?.id || `${countries.join('-')}-${eventDate}-${title}-${eventIndex}`}`;
      countries.forEach((country) => {
        const previous = perCountry.get(country);
        if (!previous || contribution > previous.contribution) {
          perCountry.set(country, {
            eventKey,
            country,
            countryName: TOP_TEN_ECONOMY_NAMES[country],
            title,
            eventDate,
            dayOffset,
            impactTier: impact.tier,
            impactMultiplier: impact.multiplier,
            timeProximity,
            contribution,
          });
        }
      });
      qualifyingEvents.push({
        eventKey,
        country: countries[0],
        countries,
        countryName: countries.map((country) => TOP_TEN_ECONOMY_NAMES[country]).join(', '),
        eventDate,
        dayOffset,
        impactTier: impact.tier,
        impactMultiplier: impact.multiplier,
        timeProximity,
        contribution,
        title,
      });
    });
  }

  const countryRows = [...perCountry.values()].sort((left, right) => (
    right.contribution - left.contribution || left.country.localeCompare(right.country)
  ));
  const weightedCountryCount = countryRows.reduce((sum, row) => sum + row.contribution, 0);
  const qualifyingCountryCount = countryRows.length;
  const todayCountryCount = countryRows.filter((row) => row.dayOffset === 0).length;
  const tomorrowCountryCount = countryRows.filter((row) => row.dayOffset === 1).length;
  const averageImportanceMultiplier = countryRows.length
    ? countryRows.reduce((sum, row) => sum + row.impactMultiplier, 0) / countryRows.length
    : 0;
  const averageTimeProximity = countryRows.length
    ? countryRows.reduce((sum, row) => sum + row.timeProximity, 0) / countryRows.length
    : 0;
  const countryImportance = Math.min(
    1,
    Math.max(0, qualifyingCountryCount / TOP_TEN_ECONOMY_CODES.length)
  );
  const weightedContribution = Math.max(0, weightedCountryCount / TOP_TEN_ECONOMY_CODES.length);
  const importance = clampImportance(1 + weightedContribution);
  const upcomingMeetings = qualifyingEvents
    .map((event) => ({
      ...event,
      selectedCountryCodes: event.countries.filter(
        (country) => perCountry.get(country)?.eventKey === event.eventKey
      ),
      selectedForWeighting: event.countries.some(
        (country) => perCountry.get(country)?.eventKey === event.eventKey
      ),
    }))
    .sort((left, right) => (
      left.dayOffset - right.dayOffset
      || right.contribution - left.contribution
      || left.country.localeCompare(right.country)
    ));
  const calendarRange = getGovernmentCalendarRange(referenceDate);

  return {
    importance,
    components: {
      mode: qualifyingCountryCount ? 'top_ten_policy_meeting_calendar' : 'default_no_qualifying_meetings',
      formula: 'clamp(1 + sum(max(importanceMultiplier * 2^(-daysUntil/3)) per country) / 10, 1, 2)',
      provider,
      fallbackReason,
      calendarStatus: calendarStatus || (fallbackReason ? 'unavailable' : 'available'),
      coverageComplete: coverageComplete ?? !fallbackReason,
      providerDiagnostics,
      sourceUrls: Array.isArray(sourceUrls) ? sourceUrls : [],
      fetchedEventCount: Number.isFinite(fetchedEventCount) ? fetchedEventCount : events.length,
      unfilteredEventCount: Number.isFinite(unfilteredEventCount) ? unfilteredEventCount : events.length,
      referenceDate: referenceKey,
      calendarStartDate: calendarRange.startDate,
      calendarEndDate: calendarRange.endDate,
      selectedAsset: `${asset?.symbol || asset?.name || ''}`.trim() || null,
      eventImpact: averageImportanceMultiplier / MEETING_IMPORTANCE_MULTIPLIERS.critical,
      averageImportanceMultiplier,
      countryImportance,
      weightedContribution,
      assetRelevance: qualifyingCountryCount ? 1 : 0,
      timeProximity: averageTimeProximity,
      qualifyingEventCount: qualifyingEvents.length,
      qualifyingCountryCount,
      todayCountryCount,
      tomorrowCountryCount,
      weightedCountryCount,
      countries: countryRows.map((row) => row.country),
      countryContributions: countryRows,
      upcomingMeetings,
      decayHalfLifeDays: GOVERNMENT_TIME_DECAY_HALF_LIFE_DAYS,
      calendarHorizonDays: GOVERNMENT_CALENDAR_HORIZON_DAYS,
      meetingImportanceMultipliers: MEETING_IMPORTANCE_MULTIPLIERS,
    },
  };
}
