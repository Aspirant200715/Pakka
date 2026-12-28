/**
 * Common repair parts and services, with names people type in Hindi, Bengali and Kannada.
 * Used only for local suggestions while editing a line; nothing here is sent anywhere.
 */
export type CatalogItem = { label: string; aka: string[] }

export const CATALOG: CatalogItem[] = [
  { label: 'Keyboard replacement', aka: ['keyboard', 'कीबोर्ड', 'কীবোর্ড', 'ಕೀಬೋರ್ಡ್', 'కీబోర్డ్', 'કીબોર્ડ'] },
  { label: 'Screen replacement', aka: ['display', 'lcd', 'स्क्रीन', 'স্ক্রিন', 'ಸ್ಕ್ರೀನ್', 'डिस्प्ले', 'స్క్రీన్', 'સ્ક્રીન'] },
  { label: 'Battery replacement', aka: ['बैटरी', 'ব্যাটারি', 'ಬ್ಯಾಟರಿ', 'బ్యాటరీ', 'બેટરી'] },
  { label: 'Charging port repair', aka: ['charging', 'port', 'चार्जिंग', 'চার্জিং', 'ಚಾರ್ಜಿಂಗ್', 'ఛార్జింగ్', 'ચાર્જિંગ'] },
  { label: 'Charger', aka: ['adapter', 'चार्जर', 'চার্জার', 'ಚಾರ್ಜರ್', 'ఛార్జర్', 'ચાર્જર'] },
  { label: 'Motherboard repair', aka: ['board', 'chip', 'मदरबोर्ड', 'মাদারবোর্ড', 'ಮದರ್‌ಬೋರ್ಡ್'] },
  { label: 'RAM upgrade', aka: ['memory', 'रैम', 'র‍্যাম', 'ರ್ಯಾಮ್'] },
  { label: 'SSD upgrade', aka: ['storage', 'hard disk', 'एसएसडी'] },
  { label: 'Hard disk replacement', aka: ['hdd', 'हार्ड डिस्क', 'হার্ড ডিস্ক'] },
  { label: 'Hinge repair', aka: ['हिंज', 'হিঞ্জ', 'ಹಿಂಜ್'] },
  { label: 'Speaker replacement', aka: ['sound', 'स्पीकर', 'স্পিকার', 'ಸ್ಪೀಕರ್', 'స్పీకర్', 'સ્પીકર'] },
  { label: 'Microphone repair', aka: ['mic', 'माइक', 'মাইক', 'ಮೈಕ್'] },
  { label: 'Camera replacement', aka: ['कैमरा', 'ক্যামেরা', 'ಕ್ಯಾಮೆರಾ', 'కెమెరా', 'કેમેરા'] },
  { label: 'Back panel replacement', aka: ['back cover', 'body', 'बैक पैनल'] },
  { label: 'Touchpad repair', aka: ['trackpad', 'mouse', 'टचपैड'] },
  { label: 'Cooling fan replacement', aka: ['fan', 'पंखा', 'ফ্যান', 'ಫ್ಯಾನ್'] },
  { label: 'Thermal paste', aka: ['heating', 'overheating'] },
  { label: 'Water damage repair', aka: ['liquid', 'पानी', 'জল', 'ನೀರು'] },
  { label: 'Software installation', aka: ['os', 'windows', 'सॉफ्टवेयर', 'সফটওয়্যার', 'ಸಾಫ್ಟ್‌ವೇರ್', 'సాఫ్ట్‌వేర్', 'સોફ્ટવેર'] },
  { label: 'Data recovery', aka: ['backup', 'डेटा', 'ডেটা', 'ಡೇಟಾ'] },
  { label: 'Virus removal', aka: ['antivirus', 'वायरस', 'ভাইরাস'] },
  { label: 'Screen guard', aka: ['tempered glass', 'स्क्रीन गार्ड'] },
  { label: 'Cleaning', aka: ['servicing', 'सफ़ाई', 'সফাই', 'পরিষ্কার', 'ಸ್ವಚ್ಛ', 'శుభ్రం', 'સફાઈ'] },
  { label: 'Service charge', aka: ['service', 'सर्विस', 'সার্ভিস', 'ಸರ್ವೀಸ್', 'సర్వీస్', 'સર્વિસ'] },
  { label: 'Labour charge', aka: ['labour', 'labor', 'मजदूरी', 'মজুরি', 'ಕೂಲಿ', 'కూలీ', 'મજૂરી'] },
  { label: 'Visiting charge', aka: ['visit', 'inspection', 'विज़िट', 'ভিজিট'] },
  { label: 'Installation charge', aka: ['install', 'fitting', 'इंस्टॉलेशन', 'ইনস্টলেশন'] },
  { label: 'AC gas refill', aka: ['gas', 'refrigerant', 'एसी गैस', 'এসি গ্যাস', 'ಎಸಿ ಗ್ಯಾಸ್', 'ఏసీ గ్యాస్', 'એસી ગેસ'] },
  { label: 'AC servicing', aka: ['ac service', 'एसी सर्विस', 'এসি সার্ভিস'] },
  { label: 'Compressor replacement', aka: ['कंप्रेसर', 'কম্প্রেসার', 'ಕಂಪ್ರೆಸರ್'] },
  { label: 'Capacitor replacement', aka: ['कैपेसिटर', 'ক্যাপাসিটর'] },
  { label: 'PCB repair', aka: ['circuit', 'पीसीबी'] },
  { label: 'Copper pipe', aka: ['pipe', 'पाइप', 'পাইপ', 'ಪೈಪ್'] },
  { label: 'Stabilizer', aka: ['voltage', 'स्टेबलाइज़र', 'স্টেবিলাইজার'] },
  { label: 'Washing machine motor', aka: ['motor', 'मोटर', 'মোটর', 'ಮೋಟಾರ್', 'మోటార్', 'મોટર'] },
  { label: 'Drum bearing', aka: ['bearing', 'बेयरिंग'] },
  { label: 'Drain pump', aka: ['pump', 'पंप', 'পাম্প'] },
  { label: 'Fridge thermostat', aka: ['thermostat', 'थर्मोस्टैट'] },
  { label: 'Door gasket', aka: ['rubber', 'गैस्केट'] },
  { label: 'Wiring', aka: ['wire', 'वायरिंग', 'ওয়্যারিং', 'ವೈರಿಂಗ್', 'వైరింగ్', 'વાયરિંગ'] },
  { label: 'Switch board', aka: ['switch', 'स्विच', 'সুইচ'] },
  { label: 'MCB replacement', aka: ['breaker', 'fuse'] },
  { label: 'Tap replacement', aka: ['plumbing', 'नल', 'কল', 'ನಲ್ಲಿ'] },
  { label: 'Spare parts', aka: ['parts', 'पुर्ज़े', 'যন্ত্রাংশ'] },
]

function norm(s: string) {
  return s.toLocaleLowerCase().normalize('NFC').trim()
}

/** Ordered subsequence match ("kbrd" ~ "keyboard"), used only after prefix matches run out. */
function fuzzy(needle: string, hay: string) {
  let i = 0
  for (const ch of hay) if (ch === needle[i]) i++
  return i === needle.length
}

/**
 * Rank suggestions for what the user has typed so far. One or two letters are enough:
 * prefix of the label first, then a word inside the label, then any alias, then fuzzy.
 */
export function suggest(query: string, limit = 6): CatalogItem[] {
  const q = norm(query)
  if (!q) return []
  const scored: [number, CatalogItem][] = []
  for (const item of CATALOG) {
    const label = norm(item.label)
    if (label === q) continue
    const aliases = item.aka.map(norm)
    let score = 0
    if (label.startsWith(q)) score = 100
    else if (label.split(/\s+/).some((w) => w.startsWith(q))) score = 80
    else if (aliases.some((a) => a.startsWith(q))) score = 70
    else if (label.includes(q) || aliases.some((a) => a.includes(q))) score = 50
    else if (q.length >= 3 && fuzzy(q, label)) score = 20
    if (score) scored.push([score - label.length / 100, item])
  }
  return scored.sort((a, b) => b[0] - a[0]).slice(0, limit).map(([, item]) => item)
}
