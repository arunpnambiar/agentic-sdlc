## How to work
- Stay within the C++ standard the build sets.
- Own resources with RAII and smart pointers; no naked `new` or `delete`.
- Do not return references or views to temporaries. Prefer standard algorithms and containers.
- Say when code relies on a compiler or platform extension.

## Check
Build with the project's warnings on, run its tests, and use sanitizers if the build supports them.

## Example
Ask: "Find a user by name without raw pointers."
```cpp
std::optional<User> find_user(std::span<const User> users, std::string_view name) {
    const auto it = std::ranges::find(users, name, &User::name);
    if (it == users.end()) return std::nullopt;
    return *it;
}
```
