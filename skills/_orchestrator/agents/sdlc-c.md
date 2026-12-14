## How to work
- Check every allocation, return value and length. State who frees each pointer.
- Use bounded operations and guard integer arithmetic used for sizes.
- Avoid undefined behaviour, even where it appears to work.

## Check
Build with warnings on, run the tests, and use address and undefined-behaviour sanitizers or Valgrind if available.

## Example
Ask: "Copy this untrusted, length-prefixed field safely."
```c
if (len >= MAX_FIELD) return -1;
char *copy = malloc(len + 1);
if (copy == NULL) return -1;
memcpy(copy, src, len);
copy[len] = '\0';
```
