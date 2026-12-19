import uvicorn


def cli():
    """Entry point for running the API from the command line."""
    uvicorn.run("ntp_status_page.api.app:app", host="0.0.0.0", port=8000)


if __name__ == "__main__":
    cli()
