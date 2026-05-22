import React, { useEffect, useState } from "react";
import { apiService } from "../services/api";
import { useI18n } from "../i18n/i18nContext";

const DISCLAIMER_VERSION = "v1.1";
const DISCLAIMER_TTL_MS = 30 * 24 * 60 * 60 * 1000;
const DISCLAIMER_ACCEPTANCE_KEY = `disclaimerAcceptance:${DISCLAIMER_VERSION}`;
const DISCLAIMER_SESSION_KEY = `disclaimerAcceptanceSession:${DISCLAIMER_VERSION}`;

const LEGAL_DISCLAIMER_LINES = [
  { text: "LEGAL DISCLAIMER & USER ACKNOWLEDGEMENT", heading: true },
  { text: "IMPORTANT LEGAL NOTICE", heading: true },
  { text: "" },
  { text: "SafeCapitAI is an information and risk-awareness platform." },
  { text: "It does not provide investment, financial, legal, or tax advice." },
  { text: "" },
  { text: "SafeCapitAI does not perform psychological, clinical, medical, or mental health assessments." },
  { text: "Any references to behavioral or psychological risk relate solely to information exposure and decision-making environments, not individual mental states." },
  { text: "" },
  { text: "All content, data, scores, indicators, and explanations provided by SafeCapitAI are for informational and educational purposes only." },
  { text: "" },
  { text: "SafeCapitAI does not:" },
  { text: "- recommend buying, selling, or holding any asset" },
  { text: "- provide personalized investment advice" },
  { text: "- act as a financial advisor, broker, or portfolio manager" },
  { text: "" },
  { text: "SafeCapitAI does not act in a fiduciary capacity and does not assume any duty to act in the best interests of users." },
  { text: "Any decisions you make based on information obtained from SafeCapitAI are made entirely at your own risk." },
  { text: "Markets involve significant risk, including the potential loss of all invested capital." },
  { text: "" },
  { text: "SafeCapitAI does not optimize, promote, or disadvantage any specific asset, market outcome, institution, or policy." },
  { text: "All analytical processes are designed solely to assess risk conditions and information exposure." },
  { text: "" },
  { text: "During periods of market stress, economic crises, elections, or extraordinary events, SafeCapitAI continues to operate in a passive, informational manner and does not issue special messages, alerts, or directives." },
  { text: "" },
  { text: "By clicking I Agree, you acknowledge and agree that:" },
  { text: "- You understand SafeCapitAI does not provide investment advice" },
  { text: "- You are solely responsible for your financial decisions" },
  { text: "- To the maximum extent permitted by law, SafeCapitAI shall not be liable for any loss or damages" },
  { text: "" },
  { text: "If you do not agree, you must exit this application." },
  { text: "" },
  { text: "Additional Jurisdiction Notice", heading: true },
  { text: "(Automatically selected based on location and applicable regulatory framework)" },
  { text: "(Automatically selected based on location)" },
  { text: "" },
  { text: "GLOBAL (ALL USERS)", heading: true },
  { text: "SafeCapitAI does not provide investment advice. All content is informational only." },
  { text: "" },
  { text: "UNITED STATES", heading: true },
  { text: "SafeCapitAI is not a registered investment advisor under U.S. law." },
  { text: "" },
  { text: "EUROPEAN UNION", heading: true },
  { text: "SafeCapitAI provides general information only and does not consider individual circumstances." },
  { text: "" },
  { text: "AUSTRALIA", heading: true },
  { text: "SafeCapitAI does not provide financial product advice under the Corporations Act 2001." },
  { text: "" },
  { text: "TURKEY", heading: true },
  { text: "SafeCapitAI does not conduct investment advisory activities under Capital Markets Board regulations." },
];

const DISCLAIMER_TEXT = LEGAL_DISCLAIMER_LINES.map((line) => line.text).join("\n");

function getSessionId() {
  const existing = localStorage.getItem("session_id");
  if (existing) return existing;
  const id = (globalThis.crypto && crypto.randomUUID) ? crypto.randomUUID() : `sess_${Date.now()}_${Math.random()}`;
  localStorage.setItem("session_id", id);
  return id;
}

function readAcceptanceRecord() {
  try {
    const raw = localStorage.getItem(DISCLAIMER_ACCEPTANCE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || parsed.version !== DISCLAIMER_VERSION) {
      localStorage.removeItem(DISCLAIMER_ACCEPTANCE_KEY);
      return null;
    }
    if (!parsed.expiresAt || Date.now() >= parsed.expiresAt) {
      localStorage.removeItem(DISCLAIMER_ACCEPTANCE_KEY);
      sessionStorage.removeItem(DISCLAIMER_SESSION_KEY);
      return null;
    }
    return parsed;
  } catch {
    localStorage.removeItem(DISCLAIMER_ACCEPTANCE_KEY);
    sessionStorage.removeItem(DISCLAIMER_SESSION_KEY);
    return null;
  }
}

function persistAcceptance(country) {
  const acceptedAt = Date.now();
  const record = {
    version: DISCLAIMER_VERSION,
    country: country || "GLOBAL",
    acceptedAt,
    expiresAt: acceptedAt + DISCLAIMER_TTL_MS,
  };
  localStorage.setItem(DISCLAIMER_ACCEPTANCE_KEY, JSON.stringify(record));
  sessionStorage.setItem(DISCLAIMER_SESSION_KEY, "true");
  return record;
}

export default function LegalAccessGate() {
  const [visible, setVisible] = useState(false);
  const [checked, setChecked] = useState(false);
  const [country, setCountry] = useState("GLOBAL");
  const { t } = useI18n();

  useEffect(() => {
    let cancelled = false;
    const existingAcceptance = sessionStorage.getItem(DISCLAIMER_SESSION_KEY) ? { country: "GLOBAL" } : null;
    if (existingAcceptance) {
      setCountry(existingAcceptance.country || "GLOBAL");
      localStorage.removeItem("disclaimerDenied");
      setVisible(false);
      sessionStorage.setItem(DISCLAIMER_SESSION_KEY, "true");
      return undefined;
    }

    const showTimer = setTimeout(() => {
      if (!cancelled) setVisible(true);
    }, 400);

    fetch("https://ipapi.co/json/")
      .then((r) => r.json())
      .then((data) => {
        if (cancelled) return;
        const c = data && data.country ? data.country : "GLOBAL";
        setCountry(c);
      })
      .catch(() => {
        if (!cancelled) setCountry("GLOBAL");
      });

    return () => {
      cancelled = true;
      clearTimeout(showTimer);
    };
  }, []);

//  const onAgree = async () => {
//    const sessionId = getSessionId();
//
//    persistAcceptance(country);
//    localStorage.setItem("disclaimerVersion", DISCLAIMER_VERSION);
//    localStorage.setItem("disclaimerCountry", country);
//    localStorage.removeItem("disclaimerDenied");
//
//    try {
//      await apiService.makeRequest("/disclaimer/accept", {
//        method: "POST",
//        body: JSON.stringify({
//          session_id: sessionId,
//          disclaimer_version: DISCLAIMER_VERSION,
//          country: country || "GLOBAL",
//          disclaimer_text: DISCLAIMER_TEXT,
//        }),
//      });
//    } catch {
//      //localStorage.removeItem(DISCLAIMER_ACCEPTANCE_KEY);
//      //sessionStorage.removeItem(DISCLAIMER_SESSION_KEY);
//      //alert(t("Unable to verify acceptance. Please try again."));
//      console.warn("Disclaimer acceptance API failed:", error);
//        }
//      return;
//    }
//
//    setChecked(false);
//    setVisible(false);
//  };
const onAgree = async () => {
  const sessionId = getSessionId();

  persistAcceptance(country);
  localStorage.setItem("disclaimerVersion", DISCLAIMER_VERSION);
  localStorage.setItem("disclaimerCountry", country);
  localStorage.removeItem("disclaimerDenied");

  try {
    await apiService.makeRequest("/disclaimer/accept", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        disclaimer_version: DISCLAIMER_VERSION,
        country: country || "GLOBAL",
        disclaimer_text: DISCLAIMER_TEXT,
      }),
    });
  } catch (error) {
    console.warn("Disclaimer acceptance API failed:", error);
  }

  setChecked(false);
  setVisible(false);
};

  const onExit = () => {
    localStorage.setItem("disclaimerDenied", "true");
    window.location.href = "about:blank";
  };

  useEffect(() => {
    if (readAcceptanceRecord()) {
      localStorage.removeItem("disclaimerDenied");
      return;
    }
    if (localStorage.getItem("disclaimerDenied") === "true") {
      setVisible(true);
    }
  }, []);

  if (!visible) return null;

  return (
    <div className="fixed inset-0 z-[99999] flex items-center justify-center bg-black/70 backdrop-blur-md px-[15%]">
      <div className="w-full max-w-none max-h-[85vh] overflow-y-auto rounded-2xl border border-border bg-card p-10 shadow-2xl">
        <h2 className="text-2xl font-bold text-foreground mb-2">{t("LEGAL DISCLAIMER & USER ACKNOWLEDGEMENT")}</h2>
        <p className="text-sm text-muted-foreground mb-4">{t("IMPORTANT LEGAL NOTICE")}</p>

        <div className="text-sm leading-relaxed text-muted-foreground">
          {LEGAL_DISCLAIMER_LINES.slice(3).map((line, index) => {
            if (!line.text) return <div key={index} className="h-3" />;
            return (
              <p key={index} className={line.heading ? "font-semibold text-foreground mt-2" : ""}>
                {t(line.text)}
              </p>
            );
          })}
        </div>

        <div className="mt-6 flex items-start gap-3">
          <input
            type="checkbox"
            className="mt-1"
            checked={checked}
            onChange={() => setChecked((v) => !v)}
          />
          <span className="text-sm text-foreground">
            {t("I understand that SafeCapitAI does not provide investment advice")}
          </span>
        </div>

        <div className="mt-8 flex justify-end gap-3">
          <button
            onClick={onExit}
            className="px-5 py-2 rounded-lg bg-secondary text-secondary-foreground hover:bg-secondary/80 transition-colors"
          >
            {t("Exit")}
          </button>

          <button
            onClick={onAgree}
            disabled={!checked}
            className="px-5 py-2 rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {t("I Agree")}
          </button>
        </div>
      </div>
    </div>
  );
}
