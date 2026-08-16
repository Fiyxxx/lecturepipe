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


if __name__ == "__main__":
    cli()
