const ANIMAL_WORDS =
  /\b(cow|buffalo|goat|sheep|calf|dog|hen|poultry|cattle|animal|livestock)s?\b/i;

const ENVIRONMENT_WORDS =
  /\b(drain|gutter|river|pond|stream|lake|well|soil|field|compost|trash|garbage|bin|waste|dispos|dump|burn|water|effluent|manure|sewage)\b/i;

const RULES = [
  {
    label: "Medicine obtained without prescription",
    test: (t) =>
      /without (a |any )?(prescription|doctor|consult)|no prescription|self[- ]?medicat|on (their|his|her|our) own|(did not|didn't|didn’t) (see|consult|visit) (a |the )?doctor|no doctor|medical shop|pharmacy/i.test(
        t
      ),
  },
  {
    label: "Antibiotic used for possible viral symptoms",
    test: (t) =>
      /\b(cold|cough|flu|runny nose|sore throat|viral)\b/i.test(t) &&
      /antibiotic|amoxicillin|azithromycin|ciprofloxacin|tablet/i.test(t),
  },
  {
    label: "Course stopped early",
    test: (t) =>
      /(stopped|quit|discontinued)\b.*\b(after|when|early|midway|halfway)|did(n't| not|n’t) (finish|complete)|not (finish|complete)(d)? (the )?course|feeling better/i.test(
        t
      ),
  },
  {
    label: "Leftover medicine reused",
    test: (t) =>
      /left ?over|old (medicine|tablet|antibiotic|stock)|expired|previous(ly)? (prescription|course)/i.test(
        t
      ),
  },
  {
    label: "Medicine shared with another person",
    test: (t) =>
      /shared|gave (it|them|the medicine|the tablets?|some) to (a |his |her |their |the )?(neighbou?r|friend|brother|sister|cousin|relative|another|other)/i.test(
        t
      ),
  },
  {
    label: "Human medicine given to an animal",
    test: (t, subject) =>
      (subject === "Animal" || ANIMAL_WORDS.test(t)) &&
      /human (medicine|tablet|antibiotic|syrup)|(family|household)'?s? (medicine|tablet|antibiotic)|medicine (meant|made) for (humans|people)|(our|my) own (tablet|medicine|antibiotic)/i.test(
        t
      ),
  },
  {
    label: "Animal medicine used without veterinary advice",
    test: (t, subject) =>
      (subject === "Animal" || ANIMAL_WORDS.test(t)) &&
      /antibiotic|medicine|tablet|injection|drug/i.test(t) &&
      !/\bvet\b|veterinar|animal doctor|livestock officer/i.test(t),
  },
  {
    label: "Possible incorrect dose",
    test: (t) =>
      /double (the )?dose|extra dose|higher dose|wrong dose|overdos|too (much|many)|half (a |the )?dose|skipp?ed (the )?doses?|missed (the )?doses?/i.test(
        t
      ),
  },
  {
    label: "Unsafe environmental disposal or contamination",
    test: (t, subject) =>
      (subject === "Environment" || ENVIRONMENT_WORDS.test(t)) &&
      /(threw|throw|dump|dumped|pour|poured|flush|flushed|discard|discarded|burn|burned|dispos|wash|washed|drain|river|pond|soil|trash|garbage|manure|water)/i.test(
        t
      ) &&
      /antibiotic|medicine|tablet|capsule|syrup|vial|bottle|wrapper|strip|waste|amoxicillin|azithromycin|ciprofloxacin/i.test(
        t
      ),
  },
];

export function classifyReport({ reportText, subjectType }) {
  const text = (reportText || "").trim();

  if (text.length < 25) {
    return { categories: ["Insufficient information"], needsReview: true };
  }

  const categories = RULES.filter((rule) =>
    rule.test(text, subjectType)
  ).map((rule) => rule.label);

  return {
    categories,
    needsReview: categories.length >= 2 || subjectType === "Environment",
  };
}
