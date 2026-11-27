import click

@click.command()
@click.option("--name", default="world")
def main(name: string) -> None:
    click.echo(f"Hello {name}!")