import click

from lecturepipe.acquisition.cookie_helper import refresh_cookies
from lecturepipe.config import load_config
from lecturepipe.pipeline import run_pipeline


@click.group()
def cli():
    pass


@cli.command(name="run")
@click.argument("url")
@click.option("--out", default="runs")
@click.option("--resume", default=None)
def run_cmd(url, out, resume):
    config = load_config()
    notes_path = run_pipeline(url, out, config, resume_run_id=resume)
    click.echo(f"notes written to {notes_path}")


@cli.group()
def auth():
    pass


@auth.command(name="refresh")
def auth_refresh():
    config = load_config()
    cookies_path = refresh_cookies(config.panopto_base_url, config.cookies_path)
    click.echo(f"cookies saved to {cookies_path}")


@cli.command(name="serve")
@click.option("--port", default=8420)
@click.option("--no-browser", is_flag=True, default=False)
def serve_cmd(port, no_browser):
    import threading
    import webbrowser

    import uvicorn

    if not no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    click.echo(f"Serving on http://127.0.0.1:{port}")
    uvicorn.run("lecturepipe.web.server:app", host="127.0.0.1", port=port)


if __name__ == "__main__":
    cli()
