from __future__ import annotations

import typer

from scm_agent.cli.commands.admin import admin_app, config_validate, db_upgrade
from scm_agent.cli.commands.batch import batch_app
from scm_agent.cli.commands.group import group_app
from scm_agent.cli.commands.repo import repo_app
from scm_agent.cli.commands.run import run_app
from scm_agent.cli.commands.schedule import schedule_app
from scm_agent.cli.commands.scheduler import scheduler_app
from scm_agent.cli.commands.sync import sync
from scm_agent.cli.context import AppContext
from scm_agent.logging import configure_logging

app = typer.Typer(
    name="scm-agent",
    help="Autonomous code maintenance agent that only opens Draft PRs.",
    no_args_is_help=True,
)
app.add_typer(repo_app, name="repo")
app.add_typer(run_app, name="run")
app.add_typer(admin_app, name="admin")
app.add_typer(group_app, name="group")
app.add_typer(schedule_app, name="schedule")
app.add_typer(batch_app, name="batch")
app.add_typer(scheduler_app, name="scheduler")

config_app = typer.Typer(help="Validate configuration.")
config_app.command("validate")(config_validate)
db_app = typer.Typer(help="Manage the database.")
db_app.command("upgrade")(db_upgrade)
app.add_typer(config_app, name="config")
app.add_typer(db_app, name="db")


@app.callback()
def callback(
    ctx: typer.Context,
    json_output: bool = typer.Option(False, "--json", help="Emit JSON to stdout."),
    no_color: bool = typer.Option(False, "--no-color", help="Disable ANSI color."),
    verbose: bool = typer.Option(False, "--verbose", help="Show stage detail."),
    debug: bool = typer.Option(False, "--debug", help="Show stack traces."),
) -> None:
    configure_logging("DEBUG" if debug else "INFO")
    ctx.obj = AppContext.build(
        json_output=json_output,
        no_color=no_color,
        verbose=verbose,
        debug=debug,
    )


app.command("sync")(sync)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
