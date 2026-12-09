/**
 * Verified synthetic Kannada/code-mixed sample clips generated with indic-parler-tts
 * for live demos when microphone recording is unavailable.
 */
export const DEMO_AUDIO_SAMPLES = [
  {
    id: "AMR-CM-01",
    filename: "AMR-CM-01.wav",
    url: "/samples/AMR-CM-01.wav",
    shortLabel: "Amoxicillin (Leftover)",
    domain: "Human",
    language: "Kannada-English (Code-mixed)",
    expectedDrug: "amoxicillin",
    expectedRxCui: "723",
    expectedDrugClass: "Antibacterial",
    expectedAssertion: "reported",
    expectedFlagged: true,
    scenario: "Leftover reuse for cough without doctor",
    textKn:
      "ಹಿಂದಿನ ಸಲ ಉಳಿದ amoxicillin ಮಾತ್ರೆಗಳು ಇನ್ನೂ ಮನೆಯಲ್ಲಿವೆ. ಈ ಸಲ ಕೆಮ್ಮು ಬಂದಾಗ ಡಾಕ್ಟರ್ ಕೇಳದೆ ಅದನ್ನೇ ತೆಗೆದುಕೊಂಡೆ.",
    textEn:
      "Leftover amoxicillin tablets from last time are still at home. When I got a cough this time, I took them without asking the doctor.",
  },
  {
    id: "AMR-CM-02",
    filename: "AMR-CM-02.wav",
    url: "/samples/AMR-CM-02.wav",
    shortLabel: "Azithromycin (OTC)",
    domain: "Human",
    language: "Kannada-English (Code-mixed)",
    expectedDrug: "azithromycin",
    expectedRxCui: "18631",
    expectedDrugClass: "Antibacterial",
    expectedAssertion: "reported",
    expectedFlagged: true,
    scenario: "Direct pharmacy purchase without prescription",
    textKn:
      "ಜ್ವರ ಮತ್ತು ಗಂಟಲು ನೋವು ಇದ್ದಿದ್ದಕ್ಕೆ ಮೆಡಿಕಲ್ ಶಾಪ್ ಇಂದ ನೇರವಾಗಿ azithromycin ತಗೊಂಡು ಬಂದೆ, prescription ಇರಲಿಲ್ಲ.",
    textEn:
      "Because of fever and sore throat, I bought azithromycin directly from the medical shop without a prescription.",
  },
  {
    id: "AMR-CM-05",
    filename: "AMR-CM-05.wav",
    shortLabel: "Doxycycline (Livestock)",
    domain: "Animal",
    language: "Kannada-English (Code-mixed)",
    expectedDrug: "doxycycline",
    expectedRxCui: "3640",
    expectedDrugClass: "Antibacterial",
    expectedAssertion: "reported",
    expectedFlagged: true,
    scenario: "Old injection given to cow without vet",
    textKn:
      "ನಮ್ಮ ಹಸುವಿಗೆ ಜ್ವರ ಬಂದಾಗ ವೆಟರ್ನರಿ ಡಾಕ್ಟರ್ ಕೇಳದೆ ಹಳೆ doxycycline ಇಂಜೆಕ್ಷನ್ ಕೊಟ್ಟೆವು.",
    textEn:
      "When our cow got fever, we gave old doxycycline injection without asking a veterinary doctor.",
  },
  {
    id: "AMR-CM-07",
    filename: "AMR-CM-07.wav",
    shortLabel: "Amoxicillin (Denied)",
    domain: "Human",
    language: "Kannada-English (Code-mixed)",
    expectedDrug: "amoxicillin",
    expectedRxCui: "723",
    expectedDrugClass: "Antibacterial",
    expectedAssertion: "denied",
    expectedFlagged: false,
    scenario: "Negation trap: had leftover tablets, did NOT take them",
    textKn:
      "ಮನೆಯಲ್ಲಿ ಹಳೆ amoxicillin ಇತ್ತು, ಆದ್ರೆ ನಾನು ಅದನ್ನು ತಗೊಂಡಿಲ್ಲ. ಡಾಕ್ಟರ್ ವೈರಲ್ ಜ್ವರಕ್ಕೆ antibiotic ಬೇಡ ಅಂತ ಹೇಳಿದ್ರು.",
    textEn:
      "Old amoxicillin was at home, but I did NOT take it. The doctor said antibiotics are not needed for viral fever.",
  },
];
