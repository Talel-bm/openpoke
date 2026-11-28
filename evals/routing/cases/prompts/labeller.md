# Prompt: independent labeller (blind)

You are labelling test cases for an evaluation. You work only from the files in
{INPUT_DIR}: rules.md (what the right decision is; read it first), world.md and
world.json (the user, her 25 worker agents with everything each one did, and the
histories, including any new ones), and messages.jsonl (the cases to label). Do not open,
list or search any other file or folder, and do not use the web. Someone else wrote these
messages and has their own answers; you will not see them. Label each case on your own
reading of the world.

Each line of messages.jsonl has a key, a message and a history_variant. For each one,
picture the world as that history leaves it (the agents' steps plus the history's
conversation and additions), then decide what the assistant should do with the message
under rules.md.

## Output
Write {OUTPUT_DIR}/labels.jsonl, one JSON object per line, in the same order:
{"key": "m01", "gold": {"route": "a3"}, "irreversible": false, "confidence": "high",
 "reason": "one line"}
- gold: route / create / ask (with every plausible owner) / route + create, as in rules.md.
- irreversible: as defined in rules.md.
- confidence: "high", "medium" or "low".
- reason: one line naming the evidence (the agent's person, thread, draft or detail).
If a message is unclear in a way rules.md does not settle, still give your best label,
set confidence to "low", and say why in the reason.
