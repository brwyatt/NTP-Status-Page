import uvicorn

from ntp_status_page.config import settings


def cli():
    """Entry point for running the API from the command line."""
    uvicorn.run("ntp_status_page.api.app:app", host=settings.host, port=settings.port)


if __name__ == "__main__":
    cli()
