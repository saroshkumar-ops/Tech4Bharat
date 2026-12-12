import type { UiLanguage } from "@/lib/types";

const EN_KEYS = {
  needsYourOk: "Needs your OK",
  listen: "Listen",
  stopListening: "Stop",
  confirm: "Confirm",
  confirmed: "Confirmed",
  holdToSpeak: "Hold and say “Yes”",
  goldIssued: "Gold issued",
  purity: "Purity",
  ghat: "Ghat",
  wage: "Wage",
  dueDate: "Due date",
  yourJobs: "Your jobs",
  passport: "Trust passport",
  nextStage: "Next stage",
  approveSettlement: "Approve account",
  usualRange: "Within the usual range",
  edgeRange: "Near the edge of the usual range",
  outsideRange: "Outside the usual range",
  duesPending: "Due to you",
  paid: "Paid",
} as const;

export type MessageKey = keyof typeof EN_KEYS;
export const ENGLISH_MESSAGES: Record<MessageKey, string> = EN_KEYS;
type Dictionary = Record<MessageKey, string>;

export const MESSAGES: Record<UiLanguage, Dictionary> = {
  EN: EN_KEYS,
  KN: {
    needsYourOk: "ನಿಮ್ಮ ಒಪ್ಪಿಗೆ ಬೇಕು",
    listen: "ಕೇಳಿ",
    stopListening: "ನಿಲ್ಲಿಸಿ",
    confirm: "ಖಚಿತಪಡಿಸಿ",
    confirmed: "ಖಚಿತವಾಗಿದೆ",
    holdToSpeak: "ಹಿಡಿದು “ಹೌದು” ಎನ್ನಿ",
    goldIssued: "ನೀಡಿದ ಚಿನ್ನ",
    purity: "ಶುದ್ಧತೆ",
    ghat: "ಘಾಟ್",
    wage: "ಕೂಲಿ",
    dueDate: "ಕೊನೆಯ ದಿನ",
    yourJobs: "ನಿಮ್ಮ ಕೆಲಸಗಳು",
    passport: "ವಿಶ್ವಾಸ ಪಾಸ್‌ಪೋರ್ಟ್",
    nextStage: "ಮುಂದಿನ ಹಂತ",
    approveSettlement: "ಲೆಕ್ಕ ಒಪ್ಪಿ",
    usualRange: "ಸಾಮಾನ್ಯ ಮಿತಿಯಲ್ಲಿದೆ",
    edgeRange: "ಸಾಮಾನ್ಯ ಮಿತಿಯ ಅಂಚಿನಲ್ಲಿದೆ",
    outsideRange: "ಸಾಮಾನ್ಯ ಮಿತಿಗಿಂತ ಹೊರಗೆ",
    duesPending: "ಬರಬೇಕಾದ ಹಣ",
    paid: "ಪಾವತಿಯಾಗಿದೆ",
  },
  HI: {
    needsYourOk: "आपकी मंज़ूरी चाहिए",
    listen: "सुनें",
    stopListening: "रोकें",
    confirm: "पुष्टि करें",
    confirmed: "पुष्टि हो गई",
    holdToSpeak: "दबाकर “हाँ” बोलें",
    goldIssued: "दिया गया सोना",
    purity: "शुद्धता",
    ghat: "घाट",
    wage: "मज़दूरी",
    dueDate: "अंतिम तिथि",
    yourJobs: "आपके काम",
    passport: "भरोसा पासपोर्ट",
    nextStage: "अगला चरण",
    approveSettlement: "हिसाब मंज़ूर करें",
    usualRange: "सामान्य सीमा में",
    edgeRange: "सामान्य सीमा के किनारे",
    outsideRange: "सामान्य सीमा से बाहर",
    duesPending: "बकाया रकम",
    paid: "भुगतान हो गया",
  },
  TE: {
    needsYourOk: "మీ ఆమోదం కావాలి",
    listen: "వినండి",
    stopListening: "ఆపండి",
    confirm: "ధృవీకరించండి",
    confirmed: "ధృవీకరించబడింది",
    holdToSpeak: "నొక్కి పట్టి “అవును” అనండి",
    goldIssued: "ఇచ్చిన బంగారం",
    purity: "స్వచ్ఛత",
    ghat: "ఘాట్",
    wage: "కూలీ",
    dueDate: "చివరి తేదీ",
    yourJobs: "మీ పనులు",
    passport: "నమ్మకం పాస్‌పోర్ట్",
    nextStage: "తదుపరి దశ",
    approveSettlement: "లెక్క ఆమోదించండి",
    usualRange: "సాధారణ పరిధిలో ఉంది",
    edgeRange: "సాధారణ పరిధి అంచున ఉంది",
    outsideRange: "సాధారణ పరిధి దాటింది",
    duesPending: "రావలసిన డబ్బు",
    paid: "చెల్లించారు",
  },
};

export const LANGUAGE_NAMES: Record<UiLanguage, string> = {
  EN: "English",
  KN: "ಕನ್ನಡ",
  HI: "हिन्दी",
  TE: "తెలుగు",
};

export function useT(language: UiLanguage) {
  return (key: MessageKey): string => MESSAGES[language][key];
}
