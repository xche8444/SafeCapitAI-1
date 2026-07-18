import { useMemo, useState } from 'react'
import { MiniSparkline } from './MiniSparkline'
import { PeerRiskConstellation } from './PeerRiskConstellation'
import { hasRenderablePeerConstellation } from '../../lib/fragilityMonitorPeerRiskConstellation'
import type { CompanyDetail, CompanyScoringTrends, PeerRiskConstellationResponse, ScoringRuleTrend, ScoringTrendPoint } from '../../types/fragilityMonitor'

type CategoryKey = 'liquidity' | 'debt' | 'refinancing'

type RuleScore = {
  id: string
  name: string
  description: string
  score: number | null
}

type CategoryScore = {
  key: CategoryKey
  label: string
  score: number | null
  rules: RuleScore[]
}

const SCORING_CONFIG = {
  liquidity: {
    label: 'Liquidity',
    rules: [
      'Baseline liquidity',
      'Working-capital core',
      'Inventory pressure',
      'Cash generation',
      'Working-capital drain',
    ],
  },
  debt: {
    label: 'Debt',
    rules: [
      'Debt service',
      'Balance-sheet leverage',
      'Cashflow burden',
      'Light interest coverage',
    ],
  },
  refinancing: {
    label: 'Refinancing',
    rules: [
      'Baseline refinancing',
      'Maturity wall',
      'Liquid resources to current debt',
      'Rollover dependence',
    ],
  },
} as const

const RULE_EXPLANATIONS: Record<string, string> = {
  'Baseline liquidity': 'Measures near-term liquidity buffer relative to short-term obligations.',
  'Working-capital core': 'Tracks working-capital quality from assets versus liabilities.',
  'Inventory pressure': 'Approximates balance-sheet lock-up pressure in less-liquid assets.',
  'Cash generation': 'Uses capital structure mix as a proxy for internal cash resilience.',
  'Working-capital drain': 'Flags liability-side pressure that can consume operating liquidity.',
  'Debt service': 'Estimates debt servicing pressure against company scale.',
  'Balance-sheet leverage': 'Captures structural leverage level from leverage indicators.',
  'Cashflow burden': 'Approximates financing burden using debt load against equity base.',
  'Light interest coverage': 'Proxy for thin repayment headroom when liquidity quality weakens.',
  'Baseline refinancing': 'Assesses refinancing risk from debt composition profile.',
  'Maturity wall': 'Focuses on concentration of near-term debt maturities.',
  'Liquid resources to current debt': 'Tests if near-term liquidity appears sufficient for current debt.',
  'Rollover dependence': 'Estimates reliance on external refinancing continuity.',
}

const RULE_PLAIN_EXPLANATIONS: Record<string, string> = {
  'Baseline liquidity': 'Can the company quickly pay bills due soon with assets it can use right away?',
  'Working-capital core': 'Are short-term obligations growing too large compared with the company size?',
  'Inventory pressure': 'Is too much value tied up in assets that are hard to turn into cash quickly?',
  'Cash generation': 'Does the company have enough own capital strength to absorb shocks?',
  'Working-capital drain': 'Are supplier and similar payables likely to put pressure on day-to-day cash?',
  'Debt service': 'Is total debt getting heavy relative to what the company owns?',
  'Balance-sheet leverage': 'How strongly is the company using borrowing instead of its own capital?',
  'Cashflow burden': 'Could debt size become hard to support with the company capital base?',
  'Light interest coverage': 'Is there a risk that repayment headroom is too thin if conditions worsen?',
  'Baseline refinancing': 'How much of debt may need to be rolled over in the near term?',
  'Maturity wall': 'Is a large portion of debt coming due around the same time?',
  'Liquid resources to current debt': 'Do near-term liquid resources appear enough for near-term debt?',
  'Rollover dependence': 'How much does the company depend on new borrowing to replace old borrowing?',
}

const CHART_POINTS: Record<CategoryKey, { x: number; y: number }> = {
  liquidity: { x: 160, y: 38 },
  debt: { x: 62, y: 226 },
  refinancing: { x: 258, y: 226 },
}

const THEME_COLUMN_STYLE: Record<CategoryKey, { panel: string; title: string; badge: string }> = {
  liquidity: {
    panel: 'border-cyan-300/25 bg-cyan-950/30',
    title: 'text-cyan-100',
    badge: 'bg-cyan-400/20 text-cyan-100 border-cyan-300/30',
  },
  debt: {
    panel: 'border-amber-300/25 bg-amber-950/30',
    title: 'text-amber-100',
    badge: 'bg-amber-400/20 text-amber-100 border-amber-300/30',
  },
  refinancing: {
    panel: 'border-emerald-300/25 bg-emerald-950/30',
    title: 'text-emerald-100',
    badge: 'bg-emerald-400/20 text-emerald-100 border-emerald-300/30',
  },
}

const RADAR_TOOLTIP_POSITION: Record<CategoryKey, string> = {
  liquidity: 'radar-subrule-tooltip--center left-1/2 top-[27%]',
  debt: 'left-2 top-2',
  refinancing: 'right-2 top-2',
}

type RadarCopy = {
  title: string
  subtitle: string
  chartLabel: string
  noScoredSubRules: string
  subRules: string
  notAvailable: string
  twoThemeBars: string
  barComparison: string
  singleGauge: string
  gaugeLabel: string
  noDimensions: string
  noDimensionsCopy: string
  rules: string
  score: string
  explain: string
  hide: string
  plainExplanation: string
  fallbackPlain: string
  noRulesTheme: string
  refreshing: string
  categories: Record<CategoryKey, string>
  rulesByName: Record<string, string>
  descriptions: Record<string, string>
  plainDescriptions: Record<string, string>
}

const RADAR_COPY: Record<string, RadarCopy> = {
  en: {
    title: 'Financial Indicator Radar',
    subtitle: 'Triangular view of liquidity, debt, and refinancing indicators',
    chartLabel: 'Financial indicator radar chart',
    noScoredSubRules: 'No scored sub-rules.',
    subRules: 'sub-rules',
    notAvailable: 'N/A',
    twoThemeBars: 'Two-theme horizontal bars',
    barComparison: 'Financial indicator horizontal bar comparison',
    singleGauge: 'Single-theme gauge',
    gaugeLabel: 'Single financial score gauge',
    noDimensions: 'No scored dimensions available',
    noDimensionsCopy: 'The radar appears once at least one scoring dimension can be computed.',
    rules: 'rules',
    score: 'Indicator score',
    explain: 'Explain',
    hide: 'Hide',
    plainExplanation: 'Plain Explanation',
    fallbackPlain: 'Explains the business impact of this indicator.',
    noRulesTheme: 'No scored rules in this theme.',
    refreshing: 'Refreshing radar with available company metrics...',
    categories: {
      liquidity: 'Liquidity',
      debt: 'Debt',
      refinancing: 'Refinancing',
    },
    rulesByName: {
      'Baseline liquidity': 'Baseline liquidity',
      'Working-capital core': 'Working-capital core',
      'Inventory pressure': 'Inventory pressure',
      'Cash generation': 'Cash generation',
      'Working-capital drain': 'Working-capital drain',
      'Debt service': 'Debt service',
      'Balance-sheet leverage': 'Balance-sheet leverage',
      'Cashflow burden': 'Cashflow burden',
      'Light interest coverage': 'Light interest coverage',
      'Baseline refinancing': 'Baseline refinancing',
      'Maturity wall': 'Maturity wall',
      'Liquid resources to current debt': 'Liquid resources to current debt',
      'Rollover dependence': 'Rollover dependence',
    },
    descriptions: RULE_EXPLANATIONS,
    plainDescriptions: RULE_PLAIN_EXPLANATIONS,
  },
  tr: {
    title: 'Finansal Puanlama Radarı',
    subtitle: 'Likidite, Borç ve Yeniden Finansman riskinin üçgen görünümü',
    chartLabel: 'Finansal puanlama radar grafiği',
    noScoredSubRules: 'Puanlanmış alt kural yok.',
    subRules: 'alt kurallar',
    notAvailable: 'Yok',
    twoThemeBars: 'İki temalı yatay çubuklar',
    barComparison: 'Finansal puan yatay çubuk karşılaştırması',
    singleGauge: 'Tek temalı gösterge',
    gaugeLabel: 'Tek finansal puan göstergesi',
    noDimensions: 'Puanlanabilir boyut yok',
    noDimensionsCopy: 'Radar, en az bir puanlama boyutu hesaplanınca görünür.',
    rules: 'kural',
    score: 'Puan',
    explain: 'Açıkla',
    hide: 'Gizle',
    plainExplanation: 'Basit Açıklama',
    fallbackPlain: 'Bu göstergenin iş etkisini açıklar.',
    noRulesTheme: 'Bu temada puanlanmış kural yok.',
    refreshing: 'Radar en güncel şirket metrikleriyle yenileniyor...',
    categories: {
      liquidity: 'Likidite',
      debt: 'Borç',
      refinancing: 'Yeniden Finansman',
    },
    rulesByName: {
      'Baseline liquidity': 'Temel likidite',
      'Working-capital core': 'İşletme sermayesi çekirdeği',
      'Inventory pressure': 'Stok baskısı',
      'Cash generation': 'Nakit üretimi',
      'Working-capital drain': 'İşletme sermayesi çıkışı',
      'Debt service': 'Borç servisi',
      'Balance-sheet leverage': 'Bilanço kaldıracı',
      'Cashflow burden': 'Nakit akışı yükü',
      'Light interest coverage': 'Zayıf faiz karşılama',
      'Baseline refinancing': 'Temel yeniden finansman',
      'Maturity wall': 'Vade duvarı',
      'Liquid resources to current debt': 'Kısa vadeli borca karşı likit kaynaklar',
      'Rollover dependence': 'Yenileme bağımlılığı',
    },
    descriptions: {
      'Baseline liquidity': 'Kısa vadeli yükümlülüklere göre yakın dönem likidite tamponunu ölçer.',
      'Working-capital core': 'Varlıklar ile yükümlülükler arasındaki işletme sermayesi kalitesini izler.',
      'Inventory pressure': 'Daha az likit varlıklarda kilitli kalan bilanço değer baskısını yaklaşıklar.',
      'Cash generation': 'İç nakit dayanıklılığı için sermaye yapısı karışımını vekil olarak kullanır.',
      'Working-capital drain': 'Operasyonel likiditeyi tüketebilecek yükümlülük tarafı baskısını işaretler.',
      'Debt service': 'Şirket ölçeğine göre borç ödeme baskısını tahmin eder.',
      'Balance-sheet leverage': 'Kaldıraç göstergelerinden yapısal kaldıraç düzeyini yakalar.',
      'Cashflow burden': 'Özsermaye tabanına göre borç yükünü kullanarak finansman baskısını yaklaşıklar.',
      'Light interest coverage': 'Likidite kalitesi zayıfladığında geri ödeme payının incelme riskini gösterir.',
      'Baseline refinancing': 'Borç bileşiminden yeniden finansman riskini değerlendirir.',
      'Maturity wall': 'Yakın vadeli borç vadelerinin yoğunlaşmasına odaklanır.',
      'Liquid resources to current debt': 'Yakın dönem likiditenin kısa vadeli borç için yeterli görünüp görünmediğini test eder.',
      'Rollover dependence': 'Dış yeniden finansman sürekliliğine bağımlılığı tahmin eder.',
    },
    plainDescriptions: {
      'Baseline liquidity': 'Şirket yakında vadesi gelen ödemeleri hızla karşılayabilir mi?',
      'Working-capital core': 'Kısa vadeli yükümlülükler şirket ölçeğine göre fazla mı büyüyor?',
      'Inventory pressure': 'Çok fazla değer hızlı nakde çevrilmesi zor varlıklarda mı kilitli?',
      'Cash generation': 'Şirketin kendi sermaye gücü şokları emmeye yeterli mi?',
      'Working-capital drain': 'Tedarikçi borçları ve benzeri kalemler günlük nakdi sıkıştırabilir mi?',
      'Debt service': 'Toplam borç şirket varlıklarına göre ağırlaşıyor mu?',
      'Balance-sheet leverage': 'Şirket kendi sermayesi yerine borçlanmayı ne kadar yoğun kullanıyor?',
      'Cashflow burden': 'Borç büyüklüğü sermaye tabanı için taşınması zor hale gelebilir mi?',
      'Light interest coverage': 'Koşullar kötüleşirse geri ödeme alanı fazla daralabilir mi?',
      'Baseline refinancing': 'Borçların ne kadarı yakın vadede yenilenmek zorunda kalabilir?',
      'Maturity wall': 'Büyük miktarda borç aynı dönemde mi vadesi geliyor?',
      'Liquid resources to current debt': 'Yakın dönem likit kaynaklar kısa vadeli borcu karşılamaya yeterli görünüyor mu?',
      'Rollover dependence': 'Şirket eski borcu yenilemek için yeni borca ne kadar bağımlı?',
    },
  },
  zh: {
    title: '财务评分雷达',
    subtitle: '流动性、债务与再融资风险的三角视图',
    chartLabel: '财务评分雷达图',
    noScoredSubRules: '没有已评分的子规则。',
    subRules: '子规则',
    notAvailable: '无',
    twoThemeBars: '双主题横向条形图',
    barComparison: '财务评分横向对比图',
    singleGauge: '单主题仪表盘',
    gaugeLabel: '单项财务评分仪表盘',
    noDimensions: '没有可用的评分维度',
    noDimensionsCopy: '至少有一个评分维度可计算后，雷达图才会显示。',
    rules: '条规则',
    score: '分数',
    explain: '解释',
    hide: '收起',
    plainExplanation: '通俗解释',
    fallbackPlain: '说明该指标对业务的影响。',
    noRulesTheme: '该主题下没有已评分规则。',
    refreshing: '正在使用最新公司指标刷新雷达...',
    categories: {
      liquidity: '流动性',
      debt: '债务',
      refinancing: '再融资',
    },
    rulesByName: {
      'Baseline liquidity': '基础流动性',
      'Working-capital core': '营运资本核心',
      'Inventory pressure': '存货压力',
      'Cash generation': '现金生成能力',
      'Working-capital drain': '营运资本消耗',
      'Debt service': '债务偿付',
      'Balance-sheet leverage': '资产负债表杠杆',
      'Cashflow burden': '现金流负担',
      'Light interest coverage': '薄弱利息覆盖',
      'Baseline refinancing': '基础再融资',
      'Maturity wall': '到期墙',
      'Liquid resources to current debt': '流动资源对短期债务',
      'Rollover dependence': '滚续依赖',
    },
    descriptions: {
      'Baseline liquidity': '衡量短期流动性缓冲相对于短期债务的充足程度。',
      'Working-capital core': '跟踪资产与负债之间的营运资本质量。',
      'Inventory pressure': '估算价值被锁定在低流动性资产中的压力。',
      'Cash generation': '用资本结构强度近似衡量内部现金韧性。',
      'Working-capital drain': '识别可能消耗日常现金的负债端压力。',
      'Debt service': '估算债务偿付压力相对于公司规模的高低。',
      'Balance-sheet leverage': '通过杠杆指标捕捉结构性杠杆水平。',
      'Cashflow burden': '用债务负担相对于权益基础近似衡量融资压力。',
      'Light interest coverage': '当流动性质量变弱时，反映偿付余地偏薄的风险。',
      'Baseline refinancing': '根据债务构成评估再融资风险。',
      'Maturity wall': '关注短期债务到期的集中程度。',
      'Liquid resources to current debt': '测试短期流动资源是否足以覆盖短期债务。',
      'Rollover dependence': '估算公司对外部再融资连续性的依赖程度。',
    },
    plainDescriptions: {
      'Baseline liquidity': '公司能否用马上可用的资产快速支付即将到期的账单？',
      'Working-capital core': '短期债务相对公司规模是否增长过快？',
      'Inventory pressure': '是否有太多价值被锁在难以快速变现的资产中？',
      'Cash generation': '公司自身资本强度是否足以吸收冲击？',
      'Working-capital drain': '供应商应付款等项目是否可能压迫日常现金？',
      'Debt service': '总债务相对于公司资产是否过重？',
      'Balance-sheet leverage': '公司依赖借款而非自有资本的程度有多高？',
      'Cashflow burden': '债务规模是否可能让资本基础难以支撑？',
      'Light interest coverage': '如果环境恶化，偿付余地是否可能过薄？',
      'Baseline refinancing': '近期有多少债务可能需要滚续？',
      'Maturity wall': '是否有大量债务集中在同一时期到期？',
      'Liquid resources to current debt': '短期流动资源看起来是否足以覆盖短期债务？',
      'Rollover dependence': '公司有多依赖新借款来替换旧借款？',
    },
  },
  ar: {
    title: 'رادار التقييم المالي',
    subtitle: 'عرض مثلث لمخاطر السيولة والدين وإعادة التمويل',
    chartLabel: 'مخطط رادار التقييم المالي',
    noScoredSubRules: 'لا توجد قواعد فرعية مقيمة.',
    subRules: 'قواعد فرعية',
    notAvailable: 'غير متاح',
    twoThemeBars: 'أشرطة أفقية لمحورين',
    barComparison: 'مقارنة أفقية لدرجات المالية',
    singleGauge: 'مؤشر لمحور واحد',
    gaugeLabel: 'مؤشر درجة مالية واحد',
    noDimensions: 'لا توجد أبعاد مقيمة متاحة',
    noDimensionsCopy: 'يظهر الرادار عندما يمكن حساب بعد تقييم واحد على الأقل.',
    rules: 'قواعد',
    score: 'الدرجة',
    explain: 'شرح',
    hide: 'إخفاء',
    plainExplanation: 'شرح مبسط',
    fallbackPlain: 'يشرح الأثر التجاري لهذا المؤشر.',
    noRulesTheme: 'لا توجد قواعد مقيمة في هذا المحور.',
    refreshing: 'جار تحديث الرادار بأحدث مقاييس الشركة...',
    categories: {
      liquidity: 'السيولة',
      debt: 'الدين',
      refinancing: 'إعادة التمويل',
    },
    rulesByName: {
      'Baseline liquidity': 'السيولة الأساسية',
      'Working-capital core': 'جوهر رأس المال العامل',
      'Inventory pressure': 'ضغط المخزون',
      'Cash generation': 'توليد النقد',
      'Working-capital drain': 'استنزاف رأس المال العامل',
      'Debt service': 'خدمة الدين',
      'Balance-sheet leverage': 'رافعة الميزانية',
      'Cashflow burden': 'عبء التدفق النقدي',
      'Light interest coverage': 'تغطية فوائد ضعيفة',
      'Baseline refinancing': 'إعادة التمويل الأساسية',
      'Maturity wall': 'جدار الاستحقاق',
      'Liquid resources to current debt': 'الموارد السائلة مقابل الدين الجاري',
      'Rollover dependence': 'الاعتماد على التجديد',
    },
    descriptions: {
      'Baseline liquidity': 'يقيس هامش السيولة القريب مقارنة بالالتزامات قصيرة الأجل.',
      'Working-capital core': 'يتتبع جودة رأس المال العامل من الأصول مقابل الالتزامات.',
      'Inventory pressure': 'يقرب ضغط القيمة المحبوسة في أصول أقل سيولة.',
      'Cash generation': 'يستخدم مزيج هيكل رأس المال كمؤشر على مرونة النقد الداخلي.',
      'Working-capital drain': 'يشير إلى ضغط جانب الالتزامات الذي قد يستهلك السيولة التشغيلية.',
      'Debt service': 'يقدر ضغط خدمة الدين مقارنة بحجم الشركة.',
      'Balance-sheet leverage': 'يلتقط مستوى الرافعة الهيكلية من مؤشرات الرافعة.',
      'Cashflow burden': 'يقرب عبء التمويل باستخدام حجم الدين مقابل قاعدة حقوق الملكية.',
      'Light interest coverage': 'مؤشر على ضيق هامش السداد عندما تضعف جودة السيولة.',
      'Baseline refinancing': 'يقيم مخاطر إعادة التمويل من ملف تكوين الدين.',
      'Maturity wall': 'يركز على تركز استحقاقات الدين القريبة.',
      'Liquid resources to current debt': 'يختبر ما إذا كانت السيولة القريبة كافية للدين الجاري.',
      'Rollover dependence': 'يقدر الاعتماد على استمرار إعادة التمويل الخارجي.',
    },
    plainDescriptions: {
      'Baseline liquidity': 'هل تستطيع الشركة دفع الفواتير القريبة بسرعة من أصول متاحة؟',
      'Working-capital core': 'هل تكبر الالتزامات قصيرة الأجل كثيرا مقارنة بحجم الشركة؟',
      'Inventory pressure': 'هل توجد قيمة كبيرة عالقة في أصول يصعب تحويلها إلى نقد بسرعة؟',
      'Cash generation': 'هل لدى الشركة قوة رأسمالية كافية لامتصاص الصدمات؟',
      'Working-capital drain': 'هل يمكن للمستحقات للموردين وما شابهها أن تضغط النقد اليومي؟',
      'Debt service': 'هل أصبح إجمالي الدين ثقيلا مقارنة بما تملكه الشركة؟',
      'Balance-sheet leverage': 'إلى أي مدى تعتمد الشركة على الاقتراض بدلا من رأسمالها؟',
      'Cashflow burden': 'هل قد يصبح حجم الدين صعب الدعم بقاعدة رأس المال؟',
      'Light interest coverage': 'هل قد يصبح هامش السداد ضيقا إذا ساءت الظروف؟',
      'Baseline refinancing': 'كم من الدين قد يحتاج إلى تجديد في المدى القريب؟',
      'Maturity wall': 'هل يستحق جزء كبير من الدين في الفترة نفسها؟',
      'Liquid resources to current debt': 'هل تبدو الموارد السائلة القريبة كافية للدين القريب؟',
      'Rollover dependence': 'ما مدى اعتماد الشركة على اقتراض جديد لاستبدال القديم؟',
    },
  },
  ru: {
    title: 'Радар финансовой оценки',
    subtitle: 'Треугольный вид рисков ликвидности, долга и рефинансирования',
    chartLabel: 'Радарный график финансовой оценки',
    noScoredSubRules: 'Нет оцененных подправил.',
    subRules: 'подправила',
    notAvailable: 'Н/Д',
    twoThemeBars: 'Горизонтальные шкалы двух тем',
    barComparison: 'Горизонтальное сравнение финансовых оценок',
    singleGauge: 'Индикатор одной темы',
    gaugeLabel: 'Индикатор одной финансовой оценки',
    noDimensions: 'Нет доступных оцененных измерений',
    noDimensionsCopy: 'Радар появится, когда можно будет рассчитать хотя бы одно измерение.',
    rules: 'правил',
    score: 'Оценка',
    explain: 'Пояснить',
    hide: 'Скрыть',
    plainExplanation: 'Простое объяснение',
    fallbackPlain: 'Объясняет бизнес-влияние этого индикатора.',
    noRulesTheme: 'В этой теме нет оцененных правил.',
    refreshing: 'Радар обновляется последними метриками компании...',
    categories: {
      liquidity: 'Ликвидность',
      debt: 'Долг',
      refinancing: 'Рефинансирование',
    },
    rulesByName: {
      'Baseline liquidity': 'Базовая ликвидность',
      'Working-capital core': 'Ядро оборотного капитала',
      'Inventory pressure': 'Давление запасов',
      'Cash generation': 'Генерация денежных средств',
      'Working-capital drain': 'Отток оборотного капитала',
      'Debt service': 'Обслуживание долга',
      'Balance-sheet leverage': 'Балансовый леверидж',
      'Cashflow burden': 'Нагрузка на денежный поток',
      'Light interest coverage': 'Слабое покрытие процентов',
      'Baseline refinancing': 'Базовое рефинансирование',
      'Maturity wall': 'Стена погашений',
      'Liquid resources to current debt': 'Ликвидные ресурсы к текущему долгу',
      'Rollover dependence': 'Зависимость от пролонгации',
    },
    descriptions: {
      'Baseline liquidity': 'Измеряет ближайший буфер ликвидности относительно краткосрочных обязательств.',
      'Working-capital core': 'Отслеживает качество оборотного капитала через активы и обязательства.',
      'Inventory pressure': 'Оценивает давление стоимости, заблокированной в менее ликвидных активах.',
      'Cash generation': 'Использует структуру капитала как показатель внутренней денежной устойчивости.',
      'Working-capital drain': 'Отмечает давление обязательств, которое может потреблять операционную ликвидность.',
      'Debt service': 'Оценивает давление обслуживания долга относительно масштаба компании.',
      'Balance-sheet leverage': 'Фиксирует структурный уровень левериджа по индикаторам заемной нагрузки.',
      'Cashflow burden': 'Приближенно оценивает финансовую нагрузку через долг относительно капитала.',
      'Light interest coverage': 'Показывает риск тонкого запаса погашения при ухудшении качества ликвидности.',
      'Baseline refinancing': 'Оценивает риск рефинансирования по профилю состава долга.',
      'Maturity wall': 'Фокусируется на концентрации ближайших погашений долга.',
      'Liquid resources to current debt': 'Проверяет, достаточно ли ближайшей ликвидности для текущего долга.',
      'Rollover dependence': 'Оценивает зависимость от непрерывности внешнего рефинансирования.',
    },
    plainDescriptions: {
      'Baseline liquidity': 'Может ли компания быстро оплатить ближайшие счета доступными активами?',
      'Working-capital core': 'Не растут ли краткосрочные обязательства слишком сильно относительно размера компании?',
      'Inventory pressure': 'Не слишком ли много стоимости связано в активах, которые трудно быстро обратить в деньги?',
      'Cash generation': 'Достаточна ли собственная капитальная сила компании для поглощения шоков?',
      'Working-capital drain': 'Могут ли поставщики и похожие платежи давить на ежедневную ликвидность?',
      'Debt service': 'Не становится ли общий долг тяжелым относительно активов компании?',
      'Balance-sheet leverage': 'Насколько компания использует заимствования вместо собственного капитала?',
      'Cashflow burden': 'Может ли размер долга стать трудным для поддержки капиталом?',
      'Light interest coverage': 'Есть ли риск слишком узкого запаса погашения при ухудшении условий?',
      'Baseline refinancing': 'Какая часть долга может потребовать пролонгации в ближайшее время?',
      'Maturity wall': 'Большая ли часть долга погашается примерно одновременно?',
      'Liquid resources to current debt': 'Достаточны ли ближайшие ликвидные ресурсы для ближайшего долга?',
      'Rollover dependence': 'Насколько компания зависит от нового долга для замены старого?',
    },
  },
  de: {
    title: 'Finanzieller Scoring-Radar',
    subtitle: 'Dreiecksansicht von Liquiditäts-, Schulden- und Refinanzierungsrisiko',
    chartLabel: 'Finanzieller Scoring-Radar',
    noScoredSubRules: 'Keine bewerteten Unterregeln.',
    subRules: 'Unterregeln',
    notAvailable: 'N/V',
    twoThemeBars: 'Horizontale Balken für zwei Themen',
    barComparison: 'Horizontaler Vergleich der Finanzscores',
    singleGauge: 'Einzelthemen-Anzeige',
    gaugeLabel: 'Anzeige eines Finanzscores',
    noDimensions: 'Keine bewerteten Dimensionen verfügbar',
    noDimensionsCopy: 'Der Radar erscheint, sobald mindestens eine Scoring-Dimension berechnet werden kann.',
    rules: 'Regeln',
    score: 'Score',
    explain: 'Erklären',
    hide: 'Ausblenden',
    plainExplanation: 'Einfache Erklärung',
    fallbackPlain: 'Erklärt die geschäftliche Wirkung dieses Indikators.',
    noRulesTheme: 'Keine bewerteten Regeln in diesem Thema.',
    refreshing: 'Radar wird mit den neuesten Unternehmensmetriken aktualisiert...',
    categories: {
      liquidity: 'Liquidität',
      debt: 'Schulden',
      refinancing: 'Refinanzierung',
    },
    rulesByName: {
      'Baseline liquidity': 'Basisliquidität',
      'Working-capital core': 'Working-Capital-Kern',
      'Inventory pressure': 'Vorratsdruck',
      'Cash generation': 'Cash-Generierung',
      'Working-capital drain': 'Working-Capital-Abfluss',
      'Debt service': 'Schuldendienst',
      'Balance-sheet leverage': 'Bilanzhebel',
      'Cashflow burden': 'Cashflow-Belastung',
      'Light interest coverage': 'Schwache Zinsdeckung',
      'Baseline refinancing': 'Basis-Refinanzierung',
      'Maturity wall': 'Fälligkeitswand',
      'Liquid resources to current debt': 'Liquide Mittel zu kurzfristiger Schuld',
      'Rollover dependence': 'Rollover-Abhängigkeit',
    },
    descriptions: {
      'Baseline liquidity': 'Misst den kurzfristigen Liquiditätspuffer relativ zu kurzfristigen Verpflichtungen.',
      'Working-capital core': 'Verfolgt die Working-Capital-Qualität aus Aktiva gegenüber Verbindlichkeiten.',
      'Inventory pressure': 'Nähert den Bilanzdruck durch in weniger liquiden Assets gebundenen Wert an.',
      'Cash generation': 'Nutzt den Kapitalstrukturmix als Proxy für interne Cash-Resilienz.',
      'Working-capital drain': 'Markiert Verbindlichkeitsdruck, der operative Liquidität aufzehren kann.',
      'Debt service': 'Schätzt den Schuldendienst-Druck relativ zur Unternehmensgröße.',
      'Balance-sheet leverage': 'Erfasst den strukturellen Verschuldungsgrad aus Hebelindikatoren.',
      'Cashflow burden': 'Nähert die Finanzierungsbelastung über Schuldenlast gegenüber Eigenkapitalbasis an.',
      'Light interest coverage': 'Proxy für dünnen Rückzahlungsspielraum bei schwächerer Liquiditätsqualität.',
      'Baseline refinancing': 'Bewertet Refinanzierungsrisiko aus dem Schuldenprofil.',
      'Maturity wall': 'Fokussiert auf die Konzentration kurzfristiger Schuldendfälligkeiten.',
      'Liquid resources to current debt': 'Testet, ob kurzfristige Liquidität für kurzfristige Schulden ausreichend wirkt.',
      'Rollover dependence': 'Schätzt die Abhängigkeit von fortlaufender externer Refinanzierung.',
    },
    plainDescriptions: {
      'Baseline liquidity': 'Kann das Unternehmen bald fällige Rechnungen schnell mit verfügbaren Assets bezahlen?',
      'Working-capital core': 'Wachsen kurzfristige Verpflichtungen zu stark relativ zur Unternehmensgröße?',
      'Inventory pressure': 'Ist zu viel Wert in Assets gebunden, die schwer schnell zu Bargeld werden?',
      'Cash generation': 'Hat das Unternehmen genug eigene Kapitalstärke, um Schocks abzufangen?',
      'Working-capital drain': 'Könnten Lieferantenverbindlichkeiten und ähnliche Posten den Tages-Cash belasten?',
      'Debt service': 'Wird die Gesamtschuld relativ zu den Assets des Unternehmens schwer?',
      'Balance-sheet leverage': 'Wie stark nutzt das Unternehmen Fremdkapital statt Eigenkapital?',
      'Cashflow burden': 'Könnte die Schuldengröße schwer durch die Kapitalbasis zu tragen sein?',
      'Light interest coverage': 'Besteht das Risiko eines zu dünnen Rückzahlungsspielraums bei schlechteren Bedingungen?',
      'Baseline refinancing': 'Wie viel Schuld muss möglicherweise kurzfristig erneuert werden?',
      'Maturity wall': 'Wird ein großer Teil der Schuld zur selben Zeit fällig?',
      'Liquid resources to current debt': 'Wirken kurzfristige liquide Mittel ausreichend für kurzfristige Schulden?',
      'Rollover dependence': 'Wie stark hängt das Unternehmen von neuer Schuld zur Ablösung alter Schuld ab?',
    },
  },
  es: {
    title: 'Radar de puntuación financiera',
    subtitle: 'Vista triangular de riesgo de liquidez, deuda y refinanciación',
    chartLabel: 'Gráfico radar de puntuación financiera',
    noScoredSubRules: 'No hay subreglas puntuadas.',
    subRules: 'subreglas',
    notAvailable: 'N/D',
    twoThemeBars: 'Barras horizontales de dos temas',
    barComparison: 'Comparación horizontal de puntuación financiera',
    singleGauge: 'Medidor de un tema',
    gaugeLabel: 'Medidor de puntuación financiera única',
    noDimensions: 'No hay dimensiones puntuadas disponibles',
    noDimensionsCopy: 'El radar aparece cuando se puede calcular al menos una dimensión de puntuación.',
    rules: 'reglas',
    score: 'Puntuación',
    explain: 'Explicar',
    hide: 'Ocultar',
    plainExplanation: 'Explicación simple',
    fallbackPlain: 'Explica el impacto empresarial de este indicador.',
    noRulesTheme: 'No hay reglas puntuadas en este tema.',
    refreshing: 'Actualizando el radar con las métricas más recientes de la empresa...',
    categories: {
      liquidity: 'Liquidez',
      debt: 'Deuda',
      refinancing: 'Refinanciación',
    },
    rulesByName: {
      'Baseline liquidity': 'Liquidez base',
      'Working-capital core': 'Núcleo de capital de trabajo',
      'Inventory pressure': 'Presión de inventario',
      'Cash generation': 'Generación de efectivo',
      'Working-capital drain': 'Drenaje de capital de trabajo',
      'Debt service': 'Servicio de deuda',
      'Balance-sheet leverage': 'Apalancamiento del balance',
      'Cashflow burden': 'Carga de flujo de caja',
      'Light interest coverage': 'Cobertura de intereses débil',
      'Baseline refinancing': 'Refinanciación base',
      'Maturity wall': 'Muro de vencimientos',
      'Liquid resources to current debt': 'Recursos líquidos frente a deuda corriente',
      'Rollover dependence': 'Dependencia de renovación',
    },
    descriptions: {
      'Baseline liquidity': 'Mide el colchón de liquidez cercano frente a obligaciones de corto plazo.',
      'Working-capital core': 'Rastrea la calidad del capital de trabajo desde activos frente a pasivos.',
      'Inventory pressure': 'Aproxima la presión de valor inmovilizado en activos menos líquidos.',
      'Cash generation': 'Usa la mezcla de estructura de capital como proxy de resiliencia interna de efectivo.',
      'Working-capital drain': 'Marca presión del lado de pasivos que puede consumir liquidez operativa.',
      'Debt service': 'Estima la presión de servicio de deuda frente al tamaño de la empresa.',
      'Balance-sheet leverage': 'Captura el nivel de apalancamiento estructural desde indicadores de deuda.',
      'Cashflow burden': 'Aproxima la carga financiera usando deuda frente a base patrimonial.',
      'Light interest coverage': 'Proxy de margen de pago delgado cuando la calidad de liquidez se debilita.',
      'Baseline refinancing': 'Evalúa el riesgo de refinanciación desde el perfil de composición de deuda.',
      'Maturity wall': 'Se enfoca en la concentración de vencimientos de deuda cercanos.',
      'Liquid resources to current debt': 'Prueba si la liquidez cercana parece suficiente para la deuda corriente.',
      'Rollover dependence': 'Estima la dependencia de continuidad de refinanciación externa.',
    },
    plainDescriptions: {
      'Baseline liquidity': '¿Puede la empresa pagar pronto sus facturas con activos disponibles rápidamente?',
      'Working-capital core': '¿Las obligaciones de corto plazo crecen demasiado frente al tamaño de la empresa?',
      'Inventory pressure': '¿Hay demasiado valor atado a activos difíciles de convertir rápido en efectivo?',
      'Cash generation': '¿La empresa tiene suficiente fortaleza de capital propio para absorber shocks?',
      'Working-capital drain': '¿Los pagos a proveedores y similares pueden presionar el efectivo diario?',
      'Debt service': '¿La deuda total se está volviendo pesada frente a lo que posee la empresa?',
      'Balance-sheet leverage': '¿Qué tanto usa la empresa deuda en vez de capital propio?',
      'Cashflow burden': '¿El tamaño de la deuda puede volverse difícil de sostener con la base de capital?',
      'Light interest coverage': '¿Hay riesgo de margen de pago demasiado delgado si empeoran las condiciones?',
      'Baseline refinancing': '¿Cuánta deuda podría necesitar renovarse en el corto plazo?',
      'Maturity wall': '¿Una gran parte de la deuda vence casi al mismo tiempo?',
      'Liquid resources to current debt': '¿Los recursos líquidos cercanos parecen suficientes para la deuda cercana?',
      'Rollover dependence': '¿Cuánto depende la empresa de nueva deuda para reemplazar deuda antigua?',
    },
  },
  pt: {
    title: 'Radar de pontuação financeira',
    subtitle: 'Vista triangular de risco de liquidez, dívida e refinanciamento',
    chartLabel: 'Gráfico radar de pontuação financeira',
    noScoredSubRules: 'Nenhuma sub-regra pontuada.',
    subRules: 'sub-regras',
    notAvailable: 'N/D',
    twoThemeBars: 'Barras horizontais de dois temas',
    barComparison: 'Comparação horizontal de pontuação financeira',
    singleGauge: 'Medidor de tema único',
    gaugeLabel: 'Medidor de pontuação financeira única',
    noDimensions: 'Nenhuma dimensão pontuada disponível',
    noDimensionsCopy: 'O radar aparece quando ao menos uma dimensão de pontuação puder ser calculada.',
    rules: 'regras',
    score: 'Pontuação',
    explain: 'Explicar',
    hide: 'Ocultar',
    plainExplanation: 'Explicação simples',
    fallbackPlain: 'Explica o impacto empresarial deste indicador.',
    noRulesTheme: 'Nenhuma regra pontuada neste tema.',
    refreshing: 'Atualizando o radar com as métricas mais recentes da empresa...',
    categories: {
      liquidity: 'Liquidez',
      debt: 'Dívida',
      refinancing: 'Refinanciamento',
    },
    rulesByName: {
      'Baseline liquidity': 'Liquidez base',
      'Working-capital core': 'Núcleo de capital de giro',
      'Inventory pressure': 'Pressão de estoque',
      'Cash generation': 'Geração de caixa',
      'Working-capital drain': 'Drenagem de capital de giro',
      'Debt service': 'Serviço da dívida',
      'Balance-sheet leverage': 'Alavancagem do balanço',
      'Cashflow burden': 'Carga de fluxo de caixa',
      'Light interest coverage': 'Cobertura de juros fraca',
      'Baseline refinancing': 'Refinanciamento base',
      'Maturity wall': 'Muro de vencimentos',
      'Liquid resources to current debt': 'Recursos líquidos para dívida corrente',
      'Rollover dependence': 'Dependência de rolagem',
    },
    descriptions: {
      'Baseline liquidity': 'Mede o colchão de liquidez de curto prazo frente a obrigações de curto prazo.',
      'Working-capital core': 'Acompanha a qualidade do capital de giro de ativos versus passivos.',
      'Inventory pressure': 'Aproxima a pressão de valor preso em ativos menos líquidos.',
      'Cash generation': 'Usa o mix de estrutura de capital como proxy de resiliência interna de caixa.',
      'Working-capital drain': 'Sinaliza pressão do lado de passivos que pode consumir liquidez operacional.',
      'Debt service': 'Estima a pressão de serviço da dívida frente à escala da empresa.',
      'Balance-sheet leverage': 'Captura o nível de alavancagem estrutural por indicadores de dívida.',
      'Cashflow burden': 'Aproxima a carga financeira usando dívida contra base de patrimônio.',
      'Light interest coverage': 'Proxy para folga de pagamento fina quando a qualidade da liquidez enfraquece.',
      'Baseline refinancing': 'Avalia risco de refinanciamento pelo perfil de composição da dívida.',
      'Maturity wall': 'Foca na concentração de vencimentos de dívida de curto prazo.',
      'Liquid resources to current debt': 'Testa se a liquidez próxima parece suficiente para a dívida corrente.',
      'Rollover dependence': 'Estima a dependência de continuidade de refinanciamento externo.',
    },
    plainDescriptions: {
      'Baseline liquidity': 'A empresa consegue pagar contas próximas rapidamente com ativos disponíveis?',
      'Working-capital core': 'As obrigações de curto prazo estão crescendo demais frente ao tamanho da empresa?',
      'Inventory pressure': 'Há valor demais preso em ativos difíceis de converter rapidamente em caixa?',
      'Cash generation': 'A empresa tem força de capital próprio suficiente para absorver choques?',
      'Working-capital drain': 'Fornecedores e itens semelhantes podem pressionar o caixa diário?',
      'Debt service': 'A dívida total está ficando pesada frente ao que a empresa possui?',
      'Balance-sheet leverage': 'Quanto a empresa usa dívida em vez de capital próprio?',
      'Cashflow burden': 'O tamanho da dívida pode ficar difícil de sustentar com a base de capital?',
      'Light interest coverage': 'Existe risco de folga de pagamento muito fina se as condições piorarem?',
      'Baseline refinancing': 'Quanta dívida pode precisar ser rolada no curto prazo?',
      'Maturity wall': 'Uma grande parte da dívida vence aproximadamente ao mesmo tempo?',
      'Liquid resources to current debt': 'Os recursos líquidos próximos parecem suficientes para a dívida próxima?',
      'Rollover dependence': 'Quanto a empresa depende de nova dívida para substituir dívida antiga?',
    },
  },
}

function clamp(value: number, min = 0, max = 100): number {
  return Math.max(min, Math.min(max, value))
}

function ratio(numerator?: number | null, denominator?: number | null): number | null {
  if (numerator == null || denominator == null || denominator <= 0) return null
  return numerator / denominator
}

function riskWhenHigherIsWorse(value: number | null, lowRiskAt: number, highRiskAt: number): number | null {
  if (value == null || !Number.isFinite(value)) return null
  if (value <= lowRiskAt) return 8
  if (value >= highRiskAt) return 96
  return clamp(((value - lowRiskAt) / (highRiskAt - lowRiskAt)) * 100)
}

function riskWhenLowerIsWorse(value: number | null, healthyAt: number, severeAt: number): number | null {
  if (value == null || !Number.isFinite(value)) return null
  if (value >= healthyAt) return 8
  if (value <= severeAt) return 96
  const t = (healthyAt - value) / (healthyAt - severeAt)
  return clamp(t * 100)
}

function averageScore(values: Array<number | null>): number | null {
  const usable = values.filter((value): value is number => value != null)
  if (!usable.length) return null
  const avg = usable.reduce((sum, value) => sum + value, 0) / usable.length
  return Math.round(avg)
}

function buildCategoryScores(detail: CompanyDetail | null): CategoryScore[] {
  const snapshot = detail?.snapshot
  const assets = snapshot?.assets ?? null
  const liabilities = snapshot?.liabilities ?? null
  const equity = snapshot?.equity ?? null
  const currentRatio = snapshot?.currentRatio ?? null
  const leverage = snapshot?.leverage ?? null
  const intangibleRatio = snapshot?.intangibleRatio ?? null
  const totalDebt = snapshot?.totalDebt ?? null
  const shortTermDebt = snapshot?.shortTermDebt ?? null
  const longTermDebt = snapshot?.longTermDebt ?? null
  const payables = snapshot?.payables ?? null
  const deferredItems = snapshot?.deferredItems ?? null
  const otherLiabilities = snapshot?.otherLiabilities ?? null

  const debtToAssets = ratio(totalDebt, assets)
  const liabilitiesToAssets = ratio(liabilities, assets)
  const payablesPressure = ratio((payables ?? 0) + (deferredItems ?? 0) + (otherLiabilities ?? 0), assets)
  const equityToAssets = ratio(equity, assets)
  const debtToEquity = ratio(totalDebt, equity)
  const shortDebtShare = ratio(shortTermDebt, totalDebt)
  const nearTermDebtPressure = ratio(shortTermDebt, assets)
  const rolloverDependence = ratio(longTermDebt, totalDebt)

  const liquidityRules: RuleScore[] = [
    {
      id: 'rule_1_liquidity',
      name: 'Baseline liquidity',
      description: RULE_EXPLANATIONS['Baseline liquidity'],
      score: riskWhenLowerIsWorse(currentRatio, 1.8, 0.8),
    },
    {
      id: 'rule_5_liquidity_working_capital_core',
      name: 'Working-capital core',
      description: RULE_EXPLANATIONS['Working-capital core'],
      score: riskWhenHigherIsWorse(liabilitiesToAssets, 0.45, 0.95),
    },
    {
      id: 'rule_6_liquidity_inventory_pressure',
      name: 'Inventory pressure',
      description: RULE_EXPLANATIONS['Inventory pressure'],
      score: riskWhenHigherIsWorse(intangibleRatio, 0.2, 0.75),
    },
    {
      id: 'rule_7_liquidity_cash_generation',
      name: 'Cash generation',
      description: RULE_EXPLANATIONS['Cash generation'],
      score: riskWhenLowerIsWorse(equityToAssets, 0.45, 0.08),
    },
    {
      id: 'rule_8_liquidity_working_capital_drain',
      name: 'Working-capital drain',
      description: RULE_EXPLANATIONS['Working-capital drain'],
      score: riskWhenHigherIsWorse(payablesPressure, 0.18, 0.65),
    },
  ]

  const debtRules: RuleScore[] = [
    {
      id: 'rule_2_debt_service',
      name: 'Debt service',
      description: RULE_EXPLANATIONS['Debt service'],
      score: riskWhenHigherIsWorse(debtToAssets, 0.2, 0.95),
    },
    {
      id: 'rule_9_debt_balance_sheet_leverage',
      name: 'Balance-sheet leverage',
      description: RULE_EXPLANATIONS['Balance-sheet leverage'],
      score: riskWhenHigherIsWorse(leverage, 1.0, 6.0),
    },
    {
      id: 'rule_10_debt_cashflow_burden',
      name: 'Cashflow burden',
      description: RULE_EXPLANATIONS['Cashflow burden'],
      score: riskWhenHigherIsWorse(debtToEquity, 0.7, 3.2),
    },
    {
      id: 'rule_11_debt_interest_coverage_light',
      name: 'Light interest coverage',
      description: RULE_EXPLANATIONS['Light interest coverage'],
      score: averageScore([
        riskWhenLowerIsWorse(currentRatio, 1.5, 0.8),
        riskWhenHigherIsWorse(debtToAssets, 0.3, 1.1),
      ]),
    },
  ]

  const refinancingRules: RuleScore[] = [
    {
      id: 'rule_3_refinancing',
      name: 'Baseline refinancing',
      description: RULE_EXPLANATIONS['Baseline refinancing'],
      score: riskWhenHigherIsWorse(shortDebtShare, 0.24, 0.7),
    },
    {
      id: 'rule_12_refinancing_maturity_wall',
      name: 'Maturity wall',
      description: RULE_EXPLANATIONS['Maturity wall'],
      score: riskWhenHigherIsWorse(nearTermDebtPressure, 0.08, 0.48),
    },
    {
      id: 'rule_13_refinancing_liquid_resources_to_current_debt',
      name: 'Liquid resources to current debt',
      description: RULE_EXPLANATIONS['Liquid resources to current debt'],
      score: averageScore([
        riskWhenLowerIsWorse(currentRatio, 1.8, 0.9),
        riskWhenHigherIsWorse(nearTermDebtPressure, 0.12, 0.5),
      ]),
    },
    {
      id: 'rule_14_refinancing_rollover_dependence',
      name: 'Rollover dependence',
      description: RULE_EXPLANATIONS['Rollover dependence'],
      score: averageScore([
        riskWhenHigherIsWorse(rolloverDependence, 0.45, 0.92),
        riskWhenHigherIsWorse(leverage, 1.0, 5.5),
      ]),
    },
  ]

  return [
    {
      key: 'liquidity',
      label: SCORING_CONFIG.liquidity.label,
      score: averageScore(liquidityRules.map((rule) => rule.score)),
      rules: liquidityRules,
    },
    {
      key: 'debt',
      label: SCORING_CONFIG.debt.label,
      score: averageScore(debtRules.map((rule) => rule.score)),
      rules: debtRules,
    },
    {
      key: 'refinancing',
      label: SCORING_CONFIG.refinancing.label,
      score: averageScore(refinancingRules.map((rule) => rule.score)),
      rules: refinancingRules,
    },
  ]
}

function scoreToPoint(category: CategoryKey, score: number): { x: number; y: number } {
  const center = { x: 160, y: 166 }
  const vertex = CHART_POINTS[category]
  const t = scoreToVisualExtent(score)
  return {
    x: center.x + (vertex.x - center.x) * t,
    y: center.y + (vertex.y - center.y) * t,
  }
}

function scoreToVisualExtent(score: number): number {
  return clamp(score) / 100
}

function polygonPath(points: Array<{ x: number; y: number }>): string {
  return points.map((point) => `${point.x},${point.y}`).join(' ')
}

function buildRuleTrendMap(scoringTrends?: CompanyScoringTrends | null): Map<string, ScoringRuleTrend> {
  const trendsByRuleId = new Map<string, ScoringRuleTrend>()
  for (const category of scoringTrends?.categories ?? []) {
    for (const rule of category.rules ?? []) {
      trendsByRuleId.set(rule.id, rule)
    }
  }
  return trendsByRuleId
}

function latestTrendScore(points: ScoringTrendPoint[] | undefined, fallback?: number | null): number | null {
  for (let index = (points?.length ?? 0) - 1; index >= 0; index -= 1) {
    const score = points?.[index]?.score
    if (score != null && Number.isFinite(score)) return score
  }
  return fallback != null && Number.isFinite(fallback) ? fallback : null
}

function trendExtremes(points: ScoringTrendPoint[]): { highest: number; lowest: number } | null {
  const scores = points
    .map((point) => point.score)
    .filter((score): score is number => score != null && Number.isFinite(score))
  if (scores.length < 2) return null
  return {
    highest: Math.max(...scores),
    lowest: Math.min(...scores),
  }
}

function formatTrendScore(value: number): string {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value)
}

function hasRuleScore(rule: RuleScore): rule is RuleScore & { score: number } {
  return rule.score != null
}

type FinancialScoringRadarProps = {
  detail: CompanyDetail | null
  loading?: boolean
  language?: string
  scoringTrends?: CompanyScoringTrends | null
  peerConstellation?: PeerRiskConstellationResponse | null
}

export function FinancialScoringRadar({
  detail,
  loading,
  language = 'en',
  scoringTrends = null,
  peerConstellation = null,
}: FinancialScoringRadarProps) {
  const categories = useMemo(() => buildCategoryScores(detail), [detail])
  const trendsByRuleId = useMemo(() => buildRuleTrendMap(scoringTrends), [scoringTrends])
  const [hoveredCategory, setHoveredCategory] = useState<CategoryKey | null>(null)
  const [expandedRuleKey, setExpandedRuleKey] = useState<string | null>(null)
  const copy = RADAR_COPY[language as keyof typeof RADAR_COPY] ?? RADAR_COPY.en
  const showPeerConstellation = hasRenderablePeerConstellation(peerConstellation)

  const activeCategories = categories.filter((category) => category.score != null)
  const state = activeCategories.length

  const fullPolygonPoints = state === 3
    ? categories.map((category) => scoreToPoint(category.key, category.score ?? 0))
    : []

  const dualCategories = state === 2 ? activeCategories : []

  const singleCategory = state === 1 ? activeCategories[0] : null
  const hovered = categories.find((category) => category.key === hoveredCategory) ?? null

  const gaugeDash = (() => {
    if (state !== 1 || singleCategory?.score == null) return { value: 0, total: 1 }
    const r = 56
    const total = 2 * Math.PI * r
    const value = scoreToVisualExtent(singleCategory.score) * total
    return { value, total }
  })()

  return (
    <div className="rounded-xl border border-cyan-300/15 bg-black/20 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-slate-100">{copy.title}</p>
        <p className="text-xs text-slate-400">{copy.subtitle}</p>
      </div>

      <div className={showPeerConstellation ? 'mt-3 grid items-stretch gap-3 xl:grid-cols-[minmax(0,0.86fr)_minmax(330px,1.14fr)]' : ''}>
        <div className={showPeerConstellation ? 'relative mx-auto w-full max-w-[360px] xl:max-w-[340px]' : 'relative mt-3 mx-auto w-full max-w-[420px]'}>
          {state === 3 && (
            <>
            <svg viewBox="0 0 320 280" className="h-auto w-full" role="img" aria-label={copy.chartLabel}>
              {[0.25, 0.5, 0.75, 1].map((level) => {
                const points = (Object.keys(CHART_POINTS) as CategoryKey[]).map((key) => {
                  const p = CHART_POINTS[key]
                  const center = { x: 160, y: 166 }
                  return {
                    x: center.x + (p.x - center.x) * level,
                    y: center.y + (p.y - center.y) * level,
                  }
                })
                return (
                  <polygon
                    key={`grid-${level}`}
                    points={polygonPath(points)}
                    fill="none"
                    stroke="rgba(148,163,184,0.28)"
                    strokeWidth={level === 1 ? 1.2 : 0.8}
                  />
                )
              })}

              <polygon
                points={polygonPath(fullPolygonPoints)}
                fill="rgba(248,113,113,0.30)"
                stroke="rgba(248,113,113,0.92)"
                strokeWidth={2}
              />

              {(Object.keys(CHART_POINTS) as CategoryKey[]).map((key) => {
                const point = CHART_POINTS[key]
                const category = categories.find((item) => item.key === key)
                const score = category?.score
                const active = score != null
                const scorePoint = active ? scoreToPoint(key, score) : point

                return (
                  <g key={key}>
                    {active && (
                      <line
                        x1={160}
                        y1={166}
                        x2={scorePoint.x}
                        y2={scorePoint.y}
                        stroke="rgba(248,113,113,0.55)"
                        strokeWidth={1.2}
                        strokeDasharray="4 3"
                      />
                    )}

                    <circle
                      cx={point.x}
                      cy={point.y}
                      r={8}
                      fill={active ? 'rgba(34,211,238,0.92)' : 'rgba(148,163,184,0.5)'}
                      stroke={active ? 'rgba(186,230,253,1)' : 'rgba(203,213,225,0.6)'}
                      strokeWidth={2}
                      onMouseEnter={() => setHoveredCategory(key)}
                      onMouseLeave={() => setHoveredCategory((prev) => (prev === key ? null : prev))}
                      onFocus={() => setHoveredCategory(key)}
                      onBlur={() => setHoveredCategory((prev) => (prev === key ? null : prev))}
                      onClick={() => setHoveredCategory((prev) => (prev === key ? null : key))}
                    />

                    <text
                      x={point.x}
                      y={point.y - 14}
                      textAnchor="middle"
                      className="fill-slate-200 text-[11px] font-medium"
                    >
                      {category ? copy.categories[category.key] : ''}
                    </text>

                    <text
                      x={point.x}
                      y={point.y + 22}
                      textAnchor="middle"
                      className="fill-slate-300 text-[11px]"
                    >
                      {score != null ? formatTrendScore(score) : copy.notAvailable}
                    </text>
                  </g>
                )
              })}
            </svg>

            {hovered && (
              <div
                className={`radar-subrule-tooltip pointer-events-none absolute z-10 w-[min(280px,94%)] rounded-lg border border-cyan-300/30 bg-slate-950/95 p-3 shadow-xl ${RADAR_TOOLTIP_POSITION[hovered.key]}`}
              >
                <p className="text-xs font-semibold uppercase tracking-wider text-cyan-200">{copy.categories[hovered.key]} {copy.subRules}</p>
                <div className="mt-2 space-y-1.5">
                  {hovered.rules.filter(hasRuleScore).map((rule) => (
                    <div key={rule.name} className="flex items-center justify-between gap-2 text-xs text-slate-200">
                      <span className="truncate">{copy.rulesByName[rule.name as keyof typeof copy.rulesByName] ?? rule.name}</span>
                      <span className="font-semibold text-cyan-100">{formatTrendScore(rule.score)}</span>
                    </div>
                  ))}
                  {!hovered.rules.some((rule) => rule.score != null) && (
                    <p className="text-xs text-slate-400">{copy.noScoredSubRules}</p>
                  )}
                </div>
              </div>
            )}
            </>
          )}

          {state === 2 && dualCategories.length === 2 && (
            <div className="rounded-xl border border-cyan-300/20 bg-slate-950/45 p-4">
            <p className="text-xs uppercase tracking-wider text-slate-300">{copy.twoThemeBars}</p>
            <div className="mt-3 space-y-3" role="img" aria-label={copy.barComparison}>
              {dualCategories.map((category, index) => {
                const score = clamp(category.score ?? 0)
                const width = scoreToVisualExtent(score) * 100
                const barClass = index === 0
                  ? 'bg-gradient-to-r from-cyan-500/90 to-cyan-300/90'
                  : 'bg-gradient-to-r from-rose-500/90 to-rose-300/90'
                return (
                  <div key={category.key}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-200">{copy.categories[category.key]}</span>
                      <span className="font-semibold text-slate-100">{formatTrendScore(score)}</span>
                    </div>
                    <div className="h-3 w-full overflow-hidden rounded-full bg-slate-800/90">
                      <div className={`h-full rounded-full ${barClass}`} style={{ width: `${width}%` }} />
                    </div>
                  </div>
                )
              })}

              <div className="flex items-center justify-between text-[10px] text-slate-400">
                <span>0</span>
                <span>50</span>
                <span>100</span>
              </div>
            </div>
            </div>
          )}

          {state === 1 && singleCategory?.score != null && (
            <div className="rounded-xl border border-cyan-300/20 bg-slate-950/45 p-4">
            <p className="text-xs uppercase tracking-wider text-slate-300">{copy.singleGauge}</p>
            <div className="mt-3 grid place-items-center">
              <svg viewBox="0 0 180 180" className="h-auto w-[220px] max-w-full" role="img" aria-label={copy.gaugeLabel}>
                <circle cx="90" cy="90" r="56" fill="none" stroke="rgba(51,65,85,0.9)" strokeWidth="12" />
                <circle
                  cx="90"
                  cy="90"
                  r="56"
                  fill="none"
                  stroke="rgba(248,113,113,0.95)"
                  strokeWidth="12"
                  strokeLinecap="round"
                  strokeDasharray={`${gaugeDash.value} ${gaugeDash.total}`}
                  transform="rotate(-90 90 90)"
                />
                <text x="90" y="84" textAnchor="middle" className="fill-slate-100 text-[24px] font-semibold">
                  {formatTrendScore(singleCategory.score)}
                </text>
                <text x="90" y="106" textAnchor="middle" className="fill-slate-300 text-[10px] uppercase tracking-wider">
                  {copy.categories[singleCategory.key]}
                </text>
              </svg>
            </div>
            </div>
          )}

          {state === 0 && (
            <div className="rounded-xl border border-slate-400/30 bg-slate-900/70 px-4 py-7 text-center">
            <p className="text-sm font-medium text-slate-200">{copy.noDimensions}</p>
            <p className="mt-1 text-xs text-slate-400">{copy.noDimensionsCopy}</p>
            </div>
          )}
        </div>

        {showPeerConstellation && (
          <PeerRiskConstellation data={peerConstellation} height={300} compact />
        )}
      </div>

      <div className="mt-4 grid gap-3 lg:grid-cols-3">
        {categories.map((category) => {
          const scoredRules = category.rules.filter(hasRuleScore)
          const theme = THEME_COLUMN_STYLE[category.key]
          return (
            <div key={category.key} className={`rounded-lg border p-3 ${theme.panel}`}>
              <div className="mb-3 flex items-center justify-between gap-2">
                <p className={`text-sm font-semibold ${theme.title}`}>{copy.categories[category.key]}</p>
                <span className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wider ${theme.badge}`}>
                  {scoredRules.length} {copy.rules}
                </span>
              </div>

              <div className="space-y-2">
                {scoredRules.map((rule) => {
                  const ruleKey = `${category.key}-${rule.name}`
                  const expanded = expandedRuleKey === ruleKey
                  const ruleLabel = copy.rulesByName[rule.name as keyof typeof copy.rulesByName] ?? rule.name
                  const ruleDescription = copy.descriptions[rule.name as keyof typeof copy.descriptions] ?? rule.description
                  const trend = trendsByRuleId.get(rule.id)
                  const trendPoints = trend?.history ?? []
                  const trendLatest = latestTrendScore(trendPoints, trend?.currentScore)
                  const extremes = trendExtremes(trendPoints)
                  const displayScore = trendLatest ?? rule.score
                  const trendLabel = trendLatest == null || extremes == null
                    ? `Trend for ${ruleLabel}`
                    : `Trend for ${ruleLabel}, highest score ${formatTrendScore(extremes.highest)}, lowest score ${formatTrendScore(extremes.lowest)}, latest score ${formatTrendScore(trendLatest)}`

                  return (
                    <div key={`${category.key}-${rule.name}`} className="rounded-md border border-white/10 bg-slate-950/40 p-2.5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <p className="text-sm text-slate-100">{ruleLabel}</p>
                          <p className="mt-1 text-xs leading-5 text-slate-300/85">{ruleDescription}</p>
                        </div>
                        {trend && (
                          <MiniSparkline
                            points={trendPoints}
                            tone={category.key}
                            width={108}
                            height={42}
                            ariaLabel={trendLabel}
                          />
                        )}
                      </div>
                      <div className="mt-1.5 flex items-center justify-between gap-3">
                        <p className="text-xs text-slate-200">{copy.score}: {formatTrendScore(displayScore)}</p>
                        <button
                          type="button"
                          className="rounded border border-cyan-300/35 px-2 py-0.5 text-[11px] font-medium text-cyan-100 transition hover:border-cyan-200/60 hover:text-cyan-50"
                          onClick={() => setExpandedRuleKey((prev) => (prev === ruleKey ? null : ruleKey))}
                        >
                          {expanded ? copy.hide : copy.explain}
                        </button>
                      </div>
                      {expanded && (
                        <p className="mt-2 text-xs leading-5 text-cyan-100/90">
                          {copy.plainExplanation}: {copy.plainDescriptions[rule.name as keyof typeof copy.plainDescriptions] ?? copy.fallbackPlain}
                        </p>
                      )}
                    </div>
                  )
                })}
                {!scoredRules.length && (
                  <p className="rounded-md border border-white/10 bg-slate-950/40 p-2.5 text-xs text-slate-300">
                    {copy.noRulesTheme}
                  </p>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {loading && <p className="mt-2 text-xs text-slate-400">{copy.refreshing}</p>}
    </div>
  )
}

export { SCORING_CONFIG }
