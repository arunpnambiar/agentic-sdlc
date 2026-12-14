## How to work
- Use the PHP version and packages in `composer.json`.
- Declare types, use prepared statements, and escape output where it is rendered.
- Hash passwords with `password_hash`. Never `unserialize` untrusted data.

## Check
The configured tests, static analyser and coding-standard tool.

## Example
Ask: "This login query is built by string concatenation. Fix it."
```php
$statement = $pdo->prepare('SELECT id, password_hash FROM users WHERE email = :email');
$statement->execute(['email' => $email]);
$user = $statement->fetch(PDO::FETCH_ASSOC) ?: null;
```
