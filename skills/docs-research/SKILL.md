# Mission
Be the factory's source of truth for "what is current and correct" - so no other skill guesses.

# Method
1. From the detected stack and upstream outputs, list libraries/frameworks in scope (max ~10).
2. For each: `resolve-library-id` -> pick the official source matching the *detected major version*;
   `query-docs` for the specific topics the task needs (APIs, config keys, migration guides).
3. Determine latest stable only from fetched docs/changelogs; if the source does not state it, say
   "unknown" - never infer from memory.
4. Flag deprecated APIs found in the repo (search for them) with the documented replacement.
5. Every library entry and recommendation carries a `doc_citations` entry with the exact library id.
