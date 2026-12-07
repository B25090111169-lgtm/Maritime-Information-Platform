// 出海内容本地化：把中文产品介绍改写成目标国语言（英 / 法 / 葡）的产品页、社媒帖、WhatsApp 短讯，
// 并标出中文原文里直译到海外会出问题的说法、成稿里不合当地习惯的措辞。
// 模板版全部在浏览器里生成；“AI 改写”把原文和模板稿发给后端，由大模型按同样规则改写。
import { countryEnglish } from "@/data/countries";

export type Lang = "en" | "fr" | "pt";
export type Format = "page" | "social" | "whatsapp";

export const LANG_LABELS: Record<Lang, string> = { en: "English", fr: "Français", pt: "Português" };

export const FORMAT_LABELS: Record<Format, { title: string; hint: string }> = {
  page: { title: "产品页", hint: "独立站、B2B 平台详情页" },
  social: { title: "社媒帖", hint: "Facebook、LinkedIn、Instagram" },
  whatsapp: { title: "WhatsApp 短讯", hint: "发给老客户或群发" },
};

export interface CountryProfile {
  code: string;
  name: string;
  /** 默认写信语言 */
  lang: Lang;
  /** 可选的其他语言（按顺序显示） */
  alt: Lang[];
  /** 信里提到的主管机构 / 制度，null 表示资料有限 */
  regulator: string | null;
  /** 信里提到的单证缩写 */
  docs: string | null;
  /** 默认目的港（英文） */
  port: string;
  /** 沟通要点（中文，给用户自己看） */
  tips: string[];
}

export const COUNTRIES: CountryProfile[] = [
  {
    code: "NG",
    name: "尼日利亚",
    lang: "en",
    alt: ["fr"],
    regulator: "SONCAP",
    docs: "PC / SC",
    port: "Lagos (Apapa)",
    tips: [
      "英语沟通。称呼重视头衔，如 Mr. / Mrs. / Engr. / Chief，知道就写上。",
      "回复速度很重要，客户常同时问多家；邮件后可附 WhatsApp 号码方便跟进。",
      "初次合作常要样品、工厂视频或第三方验厂，提前准备好。",
      "警惕“先发货后付款”和冒充买家的骗局，大额订单用信用证或预付款，并核实公司注册信息。",
    ],
  },
  {
    code: "GH",
    name: "加纳",
    lang: "en",
    alt: ["fr"],
    regulator: "GSA",
    docs: "CoA / CoC",
    port: "Tema",
    tips: [
      "英语沟通。开头先寒暄、问候，再进入正题，直接甩报价会显得生硬。",
      "称呼用 Mr. / Madam 加姓氏，熟悉后再改用名字。",
      "当地货币汇率波动大，报价写清币种（多用美元）和有效期。",
      "周边多为法语国家，客户若做转口贸易，可备一份法语版资料。",
    ],
  },
  {
    code: "KE",
    name: "肯尼亚",
    lang: "en",
    alt: [],
    regulator: "KEBS PVoC",
    docs: "CoC",
    port: "Mombasa",
    tips: [
      "商务邮件用英语；斯瓦希里语问候（Habari / Asante）可拉近关系，但正文仍用英语。",
      "内罗毕客户比较注重准时和条理，报价单建议分项列清：单价、包装、交期、付款方式。",
      "装运前须取得 PVoC 符合性证书（CoC），客户很可能第一封信就问。",
    ],
  },
  {
    code: "TZ",
    name: "坦桑尼亚",
    lang: "en",
    alt: [],
    regulator: "TBS PVoC",
    docs: "CoC",
    port: "Dar es Salaam",
    tips: [
      "斯瓦希里语使用很广，商务往来以英语为主；对年长者和职位较高者用正式称呼。",
      "见面或通话先寒暄，关系建立后再谈价格更顺。",
      "报价多用美元，写清是 FOB 还是 CIF 达累斯萨拉姆。",
    ],
  },
  {
    code: "UG",
    name: "乌干达",
    lang: "en",
    alt: [],
    regulator: "UNBS PVoC",
    docs: "CoC",
    port: "Mombasa / Dar es Salaam",
    tips: [
      "英语沟通。内陆国，货经蒙巴萨或达累斯萨拉姆转运，报价要写清到哪个港口、内陆段谁负责。",
      "客户常问“到坎帕拉总共多少钱”，可以先给到港价，再说明内陆运输另计。",
      "须按 PVoC 取得 CoC，可在信里主动说明。",
    ],
  },
  {
    code: "ZA",
    name: "南非",
    lang: "en",
    alt: [],
    regulator: "NRCS",
    docs: "LoA",
    port: "Durban",
    tips: [
      "英语沟通，商务风格相对直接、正式，邮件简洁、条理清楚更受欢迎。",
      "大企业和政府项目采购常看供应链合规（如 B-BBEE），客户问到时如实说明。",
      "受管产品须由进口方先取得 NRCS LoA，信里写“配合提供资料”，不要承诺“我们替你办好”。",
    ],
  },
  {
    code: "AO",
    name: "安哥拉",
    lang: "pt",
    alt: ["en"],
    regulator: "AGT / MINDCOM",
    docs: "CNCA",
    port: "Luanda",
    tips: [
      "葡萄牙语沟通，正式信件用 Exmo. Sr. / Exma. Sra.（尊敬的先生 / 女士）。",
      "当地外汇紧张，先和客户确认付款路径（美元来源、开证行），再谈交期。",
      "关系驱动明显，电话、视频或面谈往往比邮件推进快。",
      "水泥须做强制认证，其他建材认证尚未正式化，以最新条文为准。",
    ],
  },
  {
    code: "MZ",
    name: "莫桑比克",
    lang: "pt",
    alt: ["en"],
    regulator: "INNOQ CAP",
    docs: "CoC",
    port: "Maputo",
    tips: [
      "葡萄牙语为官方语言；靠近南非，部分进口商也能用英语沟通。",
      "受管建材每批装运前须取得 CAP 符合性证书，没有证书无法清关。",
      "正式信件用 Exmo. Sr. / Exma. Sra. 开头，结尾 Com os melhores cumprimentos。",
    ],
  },
  {
    code: "CV",
    name: "佛得角",
    lang: "pt",
    alt: [],
    regulator: null,
    docs: null,
    port: "Praia",
    tips: [
      "葡萄牙语为官方语言，日常多说克里奥尔语；商务信件用葡语。",
      "岛国市场小，订单多为拼箱、小批量，起订量可以放宽。",
      "建材强制认证暂无官方来源，单据要求请和客户逐项确认。",
    ],
  },
  {
    code: "GW",
    name: "几内亚比绍",
    lang: "pt",
    alt: ["fr"],
    regulator: null,
    docs: null,
    port: "Bissau",
    tips: [
      "葡萄牙语为官方语言，克里奥尔语普遍；周边塞内加尔、几内亚说法语，可备法语版。",
      "市场小、资料有限，认证与单证要求请和客户逐项确认。",
    ],
  },
  {
    code: "ST",
    name: "圣多美和普林西比",
    lang: "pt",
    alt: [],
    regulator: null,
    docs: null,
    port: "São Tomé",
    tips: [
      "葡萄牙语沟通。市场很小，直达航线少，常需在其他港口转运，交期要留余量。",
      "一般商品无需进口许可，提单和发票齐全即可；具体仍以客户确认为准。",
    ],
  },
];

export function countryProfile(code: string): CountryProfile | undefined {
  return COUNTRIES.find((c) => c.code === code);
}

export function languagesFor(code: string): Lang[] {
  const c = countryProfile(code);
  return c ? [c.lang, ...c.alt] : ["en"];
}

export const PRODUCTS: { id: string; zh: string; name: Record<Lang, string> }[] = [
  { id: "tiles", zh: "瓷砖", name: { en: "ceramic tiles", fr: "carreaux céramiques", pt: "azulejos e pavimentos cerâmicos" } },
  { id: "sanitary", zh: "卫浴洁具", name: { en: "sanitary ware", fr: "articles sanitaires", pt: "louça sanitária" } },
  { id: "steel", zh: "钢材", name: { en: "steel products", fr: "produits en acier", pt: "produtos de aço" } },
  { id: "pvc", zh: "PVC 管材", name: { en: "PVC pipes", fr: "tubes en PVC", pt: "tubos de PVC" } },
  { id: "aluminium", zh: "铝型材", name: { en: "aluminium profiles", fr: "profilés en aluminium", pt: "perfis de alumínio" } },
  { id: "cement", zh: "水泥", name: { en: "cement", fr: "ciment", pt: "cimento" } },
];

/** 卖点：中文给用户勾选，成稿用目标语言。 */
export const SELLING_POINTS: { id: string; zh: string; text: Record<Lang, string> }[] = [
  { id: "durable", zh: "耐磨耐用", text: { en: "Durable and wear-resistant", fr: "Résistant à l'usure et durable", pt: "Resistente ao desgaste e duradouro" } },
  { id: "waterproof", zh: "防水防潮", text: { en: "Water- and moisture-resistant", fr: "Résistant à l'eau et à l'humidité", pt: "Resistente à água e à humidade" } },
  { id: "heat", zh: "适应高温气候", text: { en: "Made for hot climates", fr: "Adapté aux climats chauds", pt: "Adequado a climas quentes" } },
  { id: "standard", zh: "按国际标准生产", text: { en: "Produced to international standards (test reports available)", fr: "Fabriqué selon les normes internationales (rapports d'essai disponibles)", pt: "Produzido segundo normas internacionais (relatórios de ensaio disponíveis)" } },
  { id: "custom", zh: "尺寸颜色可定制", text: { en: "Custom sizes and colours", fr: "Dimensions et couleurs sur mesure", pt: "Tamanhos e cores personalizados" } },
  { id: "small", zh: "支持小批量", text: { en: "Small orders and mixed containers accepted", fr: "Petites commandes et conteneurs mixtes acceptés", pt: "Aceitamos pequenas encomendas e contentores mistos" } },
  { id: "samples", zh: "提供样品", text: { en: "Samples available", fr: "Échantillons disponibles", pt: "Amostras disponíveis" } },
  { id: "fast", zh: "现货快发", text: { en: "Fast shipment from stock", fr: "Expédition rapide depuis le stock", pt: "Envio rápido a partir de stock" } },
];

export interface LocalizeInput {
  country: string;
  lang: Lang;
  format: Format;
  /** PRODUCTS 里的 id，或 "custom" */
  product: string;
  /** product = custom 时用的名称（应已是目标语言） */
  customProduct: string;
  /** 中文原文：做原文检查，AI 改写时一并发给后端 */
  source: string;
  points: string[];
  /** 规格，一行一条，原样保留 */
  specs: string;
  company: string;
  contact: string;
}

export interface LocalizedDraft {
  title: string;
  body: string;
}

function productName(input: LocalizeInput): string {
  if (input.product === "custom") return input.customProduct.trim() || PRODUCTS[0]!.name[input.lang];
  return (PRODUCTS.find((p) => p.id === input.product) ?? PRODUCTS[0]!).name[input.lang];
}

function cap(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** 认证说明句：有资料的国家点名机构与单证，资料有限的国家只说“发货前逐项确认”。 */
export function complianceLine(code: string, lang: Lang): string {
  const c = countryProfile(code);
  if (!c?.regulator || !c.docs) {
    if (lang === "en") return "Import documents are confirmed with each buyer before shipment.";
    if (lang === "fr") return "Les documents d'importation sont confirmés avec chaque client avant l'expédition.";
    return "Os documentos de importação são confirmados com cada cliente antes do embarque.";
  }
  if (lang === "en") return `We support ${c.regulator} requirements (${c.docs}) for shipments to ${countryEnglish(c.code)}.`;
  if (lang === "fr") return `Nous accompagnons les exigences ${c.regulator} (${c.docs}) pour les expéditions vers ${FR_NAMES[c.code] ?? countryEnglish(c.code)}.`;
  return `Apoiamos os requisitos ${c.regulator} (${c.docs}) para envios para ${PT_NAMES[c.code] ?? countryEnglish(c.code)}.`;
}

const FR_NAMES: Record<string, string> = {
  NG: "le Nigeria", GH: "le Ghana", KE: "le Kenya", TZ: "la Tanzanie", UG: "l'Ouganda", ZA: "l'Afrique du Sud",
  AO: "l'Angola", MZ: "le Mozambique", CV: "le Cap-Vert", GW: "la Guinée-Bissau", ST: "Sao Tomé-et-Principe",
};
const PT_NAMES: Record<string, string> = {
  NG: "a Nigéria", GH: "o Gana", KE: "o Quénia", TZ: "a Tanzânia", UG: "o Uganda", ZA: "a África do Sul",
  AO: "Angola", MZ: "Moçambique", CV: "Cabo Verde", GW: "a Guiné-Bissau", ST: "São Tomé e Príncipe",
};

const UI: Record<Lang, Record<string, string>> = {
  en: { company: "[your company]", contact: "[WhatsApp / email]", why: "Why choose us", specs: "Specifications", cert: "Certification", cta: "Send us your sizes and quantities for a quotation", ship: "Delivered to", hello: "Hello", },
  fr: { company: "[votre société]", contact: "[WhatsApp / e-mail]", why: "Nos atouts", specs: "Caractéristiques", cert: "Certification", cta: "Envoyez-nous vos dimensions et quantités pour recevoir un devis", ship: "Livraison à", hello: "Bonjour", },
  pt: { company: "[a sua empresa]", contact: "[WhatsApp / e-mail]", why: "Porquê escolher-nos", specs: "Especificações", cert: "Certificação", cta: "Envie-nos as medidas e quantidades para receber uma cotação", ship: "Entrega em", hello: "Olá", },
};

export function buildDraft(input: LocalizeInput): LocalizedDraft {
  const c = countryProfile(input.country) ?? COUNTRIES[0]!;
  const L = input.lang;
  const u = UI[L];
  const product = productName(input);
  const company = input.company.trim() || u.company!;
  const contact = input.contact.trim() || u.contact!;
  const points = SELLING_POINTS.filter((p) => input.points.includes(p.id)).map((p) => p.text[L]);
  const specs = input.specs
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
  const comp = complianceLine(c.code, L);
  const port = c.port;

  if (input.format === "page") {
    const intro: Record<Lang, string> = {
      en: `${company} manufactures ${product} for distributors, contractors and building projects in ${countryEnglish(c.code)}. ${u.ship} ${port}.`,
      fr: `${company} fabrique des ${product} pour les distributeurs, entrepreneurs et chantiers. ${u.ship} ${port}.`,
      pt: `A ${company} fabrica ${product} para distribuidores, empreiteiros e obras. ${u.ship} ${port}.`,
    };
    const lines = [intro[L], ""];
    if (points.length) lines.push(`${u.why}`, ...points.map((p) => `- ${p}`), "");
    if (specs.length) lines.push(`${u.specs}`, ...specs.map((s) => `- ${s}`), "");
    lines.push(`${u.cert}`, comp, "", `${u.cta}: ${contact}`);
    return { title: `${cap(product)} – ${company}`, body: lines.join("\n") };
  }

  if (input.format === "social") {
    const tag = `#${countryEnglish(c.code).replace(/[^A-Za-z]/g, "")}`;
    const hook: Record<Lang, string> = {
      en: `Building in ${countryEnglish(c.code)}? Our ${product} ship to ${port}.`,
      fr: `Vous construisez ? Nos ${product} sont livrés à ${port}.`,
      pt: `Está a construir? Os nossos ${product} chegam a ${port}.`,
    };
    const end: Record<Lang, string> = {
      en: `Message us for a quote: ${contact}`,
      fr: `Écrivez-nous pour un devis : ${contact}`,
      pt: `Fale connosco para uma cotação: ${contact}`,
    };
    const hashtags: Record<Lang, string> = {
      en: `${tag} #Construction #BuildingMaterials`,
      fr: `${tag} #Construction #MatériauxDeConstruction`,
      pt: `${tag} #Construção #MateriaisDeConstrução`,
    };
    const body = [hook[L], "", ...points.slice(0, 4).map((p) => `✔ ${p}`), "", end[L], "", hashtags[L]].join("\n");
    return { title: FORMAT_LABELS.social.title, body };
  }

  const wa: Record<Lang, string> = {
    en: `${u.hello}, this is ${company}. We have ${product} available for ${port}.${points.length ? ` ${points.slice(0, 2).join(". ")}.` : ""} Reply with your sizes and quantities and we will send a quotation today.`,
    fr: `${u.hello}, ici ${company}. Nous proposons des ${product} livrés à ${port}.${points.length ? ` ${points.slice(0, 2).join(". ")}.` : ""} Répondez avec vos dimensions et quantités, nous vous envoyons un devis aujourd'hui.`,
    pt: `${u.hello}, fala a ${company}. Temos ${product} com entrega em ${port}.${points.length ? ` ${points.slice(0, 2).join(". ")}.` : ""} Responda com as medidas e quantidades e enviamos a cotação hoje.`,
  };
  return { title: FORMAT_LABELS.whatsapp.title, body: wa[L] };
}

export interface SourceFlag {
  phrase: string;
  why: string;
  suggest: string;
}

/** 中文原文里直译到海外容易出问题的说法。 */
const SOURCE_RULES: { re: RegExp; why: string; suggest: string }[] = [
  { re: /全球第一|世界第一|第一品牌|行业第一|全国第一|NO\.?\s?1/i, why: "绝对化排名，海外买家不信，部分国家广告法也不允许", suggest: "换成可核实的事实：年产量、合作项目、检测报告" },
  { re: /最便宜|价格最低|超便宜|白菜价|物美价廉|低价/, why: "直译成 cheap，会被理解为质量差", suggest: "强调性价比、整柜价格优势，用 competitive" },
  { re: /国际领先|顶级|最好的|最优质|一流品质/, why: "空泛的形容词，翻译后没有信息量", suggest: "写清符合哪个标准（ISO / EN / ASTM）、哪项指标" },
  { re: /100\s*%|百分百|绝对|永不|终身/, why: "笼统承诺，出了问题容易被索赔", suggest: "写明质保年限、范围和条件" },
  { re: /包清关|包过|保证通关|免检/, why: "清关由进口国海关和认证机构决定，卖家无法保证", suggest: "改成“协助准备认证与清关文件”" },
  { re: /军工|航天级|军用/, why: "无法证明的夸大，也可能引起误会", suggest: "删去，或换成具体性能数据" },
  { re: /风水|招财|吉祥|旺/, why: "中国文化概念，非洲买家多半看不懂", suggest: "换成对当地有意义的卖点，如耐热、易清洁" },
  { re: /亲[，,！!]|亲们|宝宝们|家人们/, why: "国内电商口吻，翻成外语显得不专业", suggest: "直接称呼客户或用正式问候" },
  { re: /厂家直销|源头工厂/, why: "可以保留，但单说这一句没有说服力", suggest: "补上工厂所在地、产能或可视频验厂" },
];

export function checkSource(text: string): SourceFlag[] {
  const flags: SourceFlag[] = [];
  for (const rule of SOURCE_RULES) {
    const m = text.match(rule.re);
    if (m) flags.push({ phrase: m[0], why: rule.why, suggest: rule.suggest });
  }
  return flags;
}

export interface ToneFlag {
  phrase: string;
  why: string;
  suggest: string;
}

const TONE_RULES: { lang: Lang | "any"; re: RegExp; why: string; suggest: string }[] = [
  { lang: "en", re: /\bcheap(est)?\b/i, why: "cheap 常让人联想到质量差", suggest: "competitive / cost-effective" },
  { lang: "en", re: /\bdear friend\b/i, why: "Dear friend 是典型群发垃圾邮件开头", suggest: "用对方姓名或 Dear Purchasing Manager" },
  { lang: "en", re: /\bbest quality in the world\b|\bno\.?\s?1 in (china|the world)\b/i, why: "绝对化说法缺乏可信度", suggest: "写具体：标准号、检测报告、合作项目" },
  { lang: "en", re: /\b100%\s*guarantee/i, why: "笼统承诺容易引发纠纷", suggest: "写明质保期和范围" },
  { lang: "en", re: /\basap\b/i, why: "ASAP 显得催促且没有具体时间", suggest: "写一个具体日期" },
  { lang: "fr", re: /\bpas cher\b|\bbon marché\b/i, why: "暗示廉价、低质", suggest: "compétitif" },
  { lang: "fr", re: /\bcher ami\b/i, why: "陌生客户用“亲爱的朋友”显得不专业", suggest: "Madame, Monsieur" },
  { lang: "pt", re: /\bbarat[oa]s?\b/i, why: "暗示廉价、低质", suggest: "competitivo" },
  { lang: "pt", re: /\bcaro amigo\b/i, why: "陌生客户用“亲爱的朋友”显得不专业", suggest: "Exmo. Sr. / Exma. Sra." },
  { lang: "pt", re: /\bgarantia (de )?100%/i, why: "笼统承诺容易引发纠纷", suggest: "写明质保期和范围" },
  { lang: "any", re: /\[[^\]\n]{1,40}\]/, why: "还有方括号占位没填", suggest: "把 [ ] 里的内容换成实际信息" },
  { lang: "any", re: /!!+/, why: "连用感叹号显得不稳重", suggest: "用一个句号或感叹号" },
];

/** 检查文本里容易引起误解的措辞。 */
export function checkTone(text: string, lang: Lang): ToneFlag[] {
  const flags: ToneFlag[] = [];
  for (const rule of TONE_RULES) {
    if (rule.lang !== "any" && rule.lang !== lang) continue;
    const m = text.match(rule.re);
    if (m) flags.push({ phrase: m[0], why: rule.why, suggest: rule.suggest });
  }
  return flags;
}


export const DEFAULT_LOCALIZE: LocalizeInput = {
  country: "NG",
  lang: "en",
  format: "page",
  product: "tiles",
  customProduct: "",
  source: "",
  points: ["durable", "standard", "samples"],
  specs: "",
  company: "",
  contact: "",
};

export const EXAMPLE_SOURCE =
  "我们是佛山源头工厂，全球第一品牌，专业生产瓷砖二十年，价格最低，质量百分百保证，包清关！规格 600×600 mm、800×800 mm，耐磨防滑。";
