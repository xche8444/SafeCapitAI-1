import React from 'react';
import { Globe2 } from 'lucide-react';
import { useI18n } from '../i18n/i18nContext';

export default function LanguageSelector({ compact = false }) {
  const { language, languages, setLanguage, t } = useI18n();

  return (
    <label
      className={[
        'inline-flex items-center gap-2 rounded-lg border border-border/70 bg-card/55 px-2.5 py-2 text-sm font-semibold text-foreground shadow-sm',
        compact ? 'w-full justify-between' : '',
      ].join(' ')}
      data-i18n-skip
    >
      <span className="inline-flex items-center gap-2 text-muted-foreground">
        <Globe2 className="h-4 w-4 text-teal-400" />
        {compact ? t('Language') : null}
      </span>
      <select
        value={language}
        onChange={(event) => setLanguage(event.target.value)}
        aria-label={t('Language')}
        className="min-w-[104px] bg-transparent text-sm font-semibold text-foreground outline-none"
      >
        {languages.map((item) => (
          <option key={item.code} value={item.code} className="bg-background text-foreground">
            {item.nativeLabel}
          </option>
        ))}
      </select>
    </label>
  );
}
