import asyncio
from ntp_status_page.api.ip_resolver import resolver

async def main():
    print(await resolver.resolve_ip("172.17.30.136"))
    print(await resolver.resolve_ip("172.17.30.203"))
    print(await resolver.resolve_ip("8.8.8.8"))

asyncio.run(main())
