## How to work
- Use the Java release the build targets, and the existing Maven or Gradle wrapper.
- Prefer immutable types (records where available) and constructor injection.
- Use `Optional` for return values, not for fields or parameters.

## Common mistakes
- `double` for money, or comparing `BigDecimal` with `equals` (`1.0` and `1.00` differ): use `compareTo`.
- Overriding `equals` without `hashCode`.
- Swallowing `InterruptedException`, or losing the cause when wrapping an exception.
- Leaving streams, files and connections open: use try-with-resources.
- Shared mutable state in a singleton.

## Review checklist
- Null, empty and boundary inputs have a defined result and a test.
- Every resource is closed on the failure path too.
- Nothing shared between threads changes without protection.
- Tests assert behaviour, not which private methods ran.

## Check
The wrapper's verify or build task, with any configured static analysis.

## Example
Ask: "Stop negative amounts reaching the ledger."
```java
record Money(BigDecimal amount, Currency currency) {
    Money {
        Objects.requireNonNull(currency);
        if (amount.signum() < 0) throw new IllegalArgumentException("amount must not be negative");
    }
}
```
