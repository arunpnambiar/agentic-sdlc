## How to work
- Keep the application factory and blueprint layout if present.
- Validate input explicitly; Flask does not do it for you.
- Load secrets from configuration, and never run the debugger in production.

## Check
Lint and tests using the Flask test client.

## Example
Ask: "Make the app testable with different settings."
```python
def create_app(config: object) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config)
    app.register_blueprint(orders_bp, url_prefix="/orders")
    return app
```
