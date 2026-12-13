## Purpose
Ship interfaces that work for every user, screen size and data state.
## When to use this
A user-facing page, component or interaction is built or changed.
## Inputs
- The design or description.
- Existing components, tokens and state conventions.
## Steps
1. Read similar components and the design tokens; reuse before creating.
2. Decide what state is local, shared, from the server or in the URL.
3. Build with semantic elements, then style with tokens.
4. Implement loading, empty, error, partial and success states.
5. Check keyboard use, focus, labels and contrast; check narrow and wide screens.
6. Test behaviour the way a user triggers it.
## Decisions
- If a value can be derived, then do not store it.
- If a native element does the job, then do not rebuild it with a div.
- If a component takes many boolean props, then compose smaller ones.
## Definition of done
All states render, the screen works by keyboard, and no raw value replaces an existing token.
## Edge cases
- Very long text, zero items, thousands of items, slow network, double submit.
- Indian and other locales: format numbers, currency and dates with the locale API.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Accessibility comes later" | Retrofitting means rebuilding the component. |
| "The API is fast, no loading state" | It is not fast on a weak mobile network. |
## Red flags
- Click handlers on non-interactive elements.
- Every screen centred cards with the same gradient, ignoring the product's design.
