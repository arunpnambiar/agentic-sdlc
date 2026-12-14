## How to work
- Use the Java release the build targets, and the existing Maven or Gradle wrapper.
- Prefer immutable types (records where available) and constructor injection.
- Close resources with try-with-resources. Never swallow an exception or lose its cause.
- Use `Optional` for return values, not for fields or parameters.

## Check
The wrapper's test or verify task, plus any configured static analysis.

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
