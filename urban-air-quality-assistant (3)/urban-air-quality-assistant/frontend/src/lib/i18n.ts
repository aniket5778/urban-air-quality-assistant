export type Locale = "en" | "hi" | "mr" | "es";

export const UI_STRINGS: Record<Locale, Record<string, string>> = {
  en: {
    outdoorPm: "Outdoor PM2.5",
    indoorPm: "Est. Indoor PM2.5",
    safeWindow: "Safe Airing Window",
    dailyImpact: "Your Daily Impact",
    reportSmog: "Report Local Smog Spike",
  },
  hi: {
    outdoorPm: "बाहरी PM2.5 स्तर",
    indoorPm: "घर के अंदर अनुमानित PM2.5",
    safeWindow: "खिड़कियां खोलने का सुरक्षित समय",
    dailyImpact: "आपका दैनिक सकारात्मक प्रभाव",
    reportSmog: "स्थानीय धुएं/प्रदूषण की सूचना दें",
  },
  mr: {
    outdoorPm: "बाहेरील PM2.5 पातळी",
    indoorPm: "घरातील अंदाजे PM2.5",
    safeWindow: "खिडक्या उघडण्याची सुरक्षित वेळ",
    dailyImpact: "तुमचा दैनंदिन सकारात्मक परिणाम",
    reportSmog: "स्थानिक प्रदूषणाची तक्रार नोंदवा",
  },
  es: {
    outdoorPm: "PM2.5 Exterior",
    indoorPm: "PM2.5 Interior Est.",
    safeWindow: "Ventana Segura de Ventilación",
    dailyImpact: "Tu Impacto Diario",
    reportSmog: "Reportar Pico de Smog Local",
  },
};
