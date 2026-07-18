import asyncio

from app.container_handlers import CONTAINER_MANAGER


async def main() -> None:
    feedback, is_error = await CONTAINER_MANAGER.bash_tool_helper(
        "smoke-test-session", "cd .. && pwd && ls -la .", 30, False
    )
    print("IS_ERROR:", is_error)
    print("FEEDBACK:")
    print(feedback)
    await CONTAINER_MANAGER.destroy_session("smoke-test-session", remove_files=True)


if __name__ == "__main__":
    asyncio.run(main())
