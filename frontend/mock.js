// Demo data so every screen renders without a backend.
// Shapes match backend/app/schemas/intelligence.py and the API contract v1.0.
// A winter dish: Dadi's gajar ka halwa.

window.MOCK = (() => {
  const RID = "demo-recording-0001";
  const SPEAKER = "demo-speaker-dadi";

  const segments = [
    { id: "seg-1", start_ms: 0, end_ms: 6500,
      original_text: "Dekho beta, aaj hum sardiyon wala gajar ka halwa banayenge.",
      normalized_text: "Look child, today we will make winter-style carrot halwa." },
    { id: "seg-2", start_ms: 6500, end_ms: 13000,
      original_text: "Ek kilo gajar ko achhe se dho ke kaddukas kar lo.",
      normalized_text: "Wash 1 kg of carrots well and grate them." },
    { id: "seg-3", start_ms: 13000, end_ms: 21000,
      original_text: "Kadhai mein thoda sa ghee garam karo, gajar daal ke dus minute bhuno.",
      normalized_text: "Heat a little ghee in a kadhai, add the carrots and roast for ten minutes." },
    { id: "seg-4", start_ms: 21000, end_ms: 29000,
      original_text: "Phir aadha litre doodh daalo aur dheemi aanch pe pakao jab tak doodh sukh na jaye.",
      normalized_text: "Then add half a litre of milk and cook on low heat until the milk dries up." },
    { id: "seg-5", start_ms: 29000, end_ms: 35000,
      original_text: "Kesar itna sa, thode doodh mein bhigo ke daal do.",
      normalized_text: "Soak this much saffron in a little milk and add it." },
    { id: "seg-6", start_ms: 35000, end_ms: 41000,
      original_text: "Ab cheeni andaaz se daal do, jitna meetha pasand ho.",
      normalized_text: "Now add sugar by feel, as sweet as you like." },
    { id: "seg-7", start_ms: 41000, end_ms: 48000,
      original_text: "Elaichi chutki bhar, aur ek mutthi kaju badaam daal ke mila do.",
      normalized_text: "A pinch of cardamom, and a handful of cashews and almonds, then mix." },
    { id: "seg-8", start_ms: 48000, end_ms: 55000,
      original_text: "Jab ghee kinaare chhodne lage, samajh lo halwa tayyar hai.",
      normalized_text: "When the ghee starts leaving the edges, the halwa is ready." },
  ];

  const cues = [
    { cue_id: "cue-1", phrase: "thoda sa", phrase_key: "thoda_sa", category: "SUBJECTIVE_QUANTITY",
      ingredient: "ghee", context: "roasting", status: "UNRESOLVED", transcript_segment_id: "seg-3", calibration_version_id: null },
    { cue_id: "cue-2", phrase: "itna sa", phrase_key: "itna", category: "DEICTIC_QUANTITY",
      ingredient: "kesar", context: "soaking", status: "UNRESOLVED", transcript_segment_id: "seg-5", calibration_version_id: null },
    { cue_id: "cue-3", phrase: "andaaz se", phrase_key: "andaaz_se", category: "SUBJECTIVE_QUANTITY",
      ingredient: "cheeni", context: "sweetening", status: "UNRESOLVED", transcript_segment_id: "seg-6", calibration_version_id: null },
    { cue_id: "cue-4", phrase: "chutki bhar", phrase_key: "chutki_bhar", category: "SUBJECTIVE_QUANTITY",
      ingredient: "elaichi", context: null, status: "UNRESOLVED", transcript_segment_id: "seg-7", calibration_version_id: null },
    { cue_id: "cue-5", phrase: "ek mutthi", phrase_key: "mutthi_bhar", category: "SUBJECTIVE_QUANTITY",
      ingredient: "kaju", context: null, status: "UNRESOLVED", transcript_segment_id: "seg-7", calibration_version_id: null },
  ];

  // Dadi's calibrations from earlier recipes (shown as "previously calibrated").
  const rules = [
    { calibration_rule_id: "rule-ghee", phrase_key: "thoda_sa", ingredient_key: "ghee", context_key: "roasting",
      calibration_version_id: "ver-ghee-2", version: 2, quantity: 2, unit: "tbsp" },
    { calibration_rule_id: "rule-kaju", phrase_key: "mutthi_bhar", ingredient_key: "kaju", context_key: null,
      calibration_version_id: "ver-kaju-1", version: 1, quantity: 30, unit: "g" },
  ];

  const stated = [
    { ingredient: "gajar", quantity: 1, unit: "kg", seg: "seg-2" },
    { ingredient: "doodh", quantity: 500, unit: "ml", seg: "seg-4" },
  ];

  const steps = [
    { n: 1, seg: ["seg-2"], instruction: "Wash 1 kg carrots (gajar) well and grate them.", check: null, ings: ["gajar"] },
    { n: 2, seg: ["seg-3"], instruction: "Heat ghee in a kadhai, add the grated carrots and roast for 10 minutes.",
      check: "Roast for about ten minutes (\"dus minute bhuno\").", ings: ["ghee"] },
    { n: 3, seg: ["seg-4"], instruction: "Add 500 ml milk and cook on low heat.",
      check: "Keep cooking until the milk dries up (\"doodh sukh na jaye\").", ings: ["doodh"] },
    { n: 4, seg: ["seg-5"], instruction: "Soak saffron (kesar) in a little milk and add it.", check: null, ings: ["kesar"] },
    { n: 5, seg: ["seg-6"], instruction: "Add sugar (cheeni) to taste.", check: "As sweet as you like (\"jitna meetha pasand ho\").", ings: ["cheeni"] },
    { n: 6, seg: ["seg-7"], instruction: "Add a pinch of cardamom (elaichi) and a handful of cashews and almonds, then mix.",
      check: null, ings: ["elaichi", "kaju"] },
    { n: 7, seg: ["seg-8"], instruction: "Keep cooking until the halwa is done.",
      check: "Ghee starts leaving the edges of the kadhai (\"ghee kinaare chhodne lage\").", ings: [] },
  ];

  const segById = Object.fromEntries(segments.map((s) => [s.id, s]));
  const ev = (id) => {
    const s = segById[id];
    return { transcript_segment_id: s.id, clip_start_ms: s.start_ms, clip_end_ms: s.end_ms, original_text: s.original_text };
  };

  // Builds the recipe the same way the backend labels it: confirmed calibration -> CALIBRATED,
  // explicit amount -> STATED, vague phrase -> APPROXIMATE, shown-not-said ("itna") -> UNRESOLVED.
  function recipe(calibrated) {
    const ingredients = stated.map((s) => ({
      ingredient: s.ingredient, quantity: s.quantity, unit: s.unit, calibration_status: "STATED", calibration_version_id: null,
    }));
    for (const c of cues) {
      const cal = calibrated[c.cue_id];
      if (cal) {
        ingredients.push({ ingredient: c.ingredient, quantity: cal.quantity, unit: cal.unit,
          calibration_status: "CALIBRATED", calibration_version_id: cal.calibration_version_id });
      } else {
        ingredients.push({ ingredient: c.ingredient, quantity: null, unit: null,
          calibration_status: c.category === "DEICTIC_QUANTITY" ? "UNRESOLVED" : "APPROXIMATE", calibration_version_id: null });
      }
    }
    const byName = Object.fromEntries(ingredients.map((i) => [i.ingredient, i]));
    const stepsOut = steps.map((s) => ({
      step_id: "step-" + s.n, step_number: s.n, instruction: s.instruction, visual_checkpoint: s.check, evidence: s.seg.map(ev),
      _ings: s.ings,
    }));
    return {
      recipe_id: "demo-recipe-0001", recording_id: RID, title: "Dadi's gajar ka halwa", status: "COMPLETED",
      created_at: new Date().toISOString(), ingredients,
      steps: stepsOut.map(({ _ings, ...s }) => s),
      _cooking: stepsOut.map((s) => ({
        step_id: s.step_id, position: s.step_number, total_steps: stepsOut.length, instruction: s.instruction,
        visual_checkpoint: s.visual_checkpoint, dadi_said: s.evidence, amounts: s._ings.map((n) => byName[n]).filter(Boolean),
      })),
    };
  }

  return { RID, SPEAKER, segments, cues, rules, recipe };
})();
