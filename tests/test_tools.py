import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from langchain.tools import ToolRuntime
from langgraph.types import Command
from langchain_core.messages import ToolMessage

from app.agent_registry.tools.todo_tools import write_todos, read_todos
from app.agent_registry.tools.file_tools import (
    bash_tool,
    view_file,
    str_replace,
    create_file,
    insert,
    present_files,
)
from app.container_handlers.errors import ContainerFileSystemError


class TestTools(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Construct a common mock ToolRuntime
        self.mock_runtime = MagicMock(spec=ToolRuntime)
        self.mock_runtime.tool_call_id = "test_call_id"
        self.mock_runtime.state = {}
        self.mock_runtime.config = {"configurable": {"thread_id": "test_thread_id"}}

    # ==========================================
    # 1. write_todos Tests
    # ==========================================
    def test_write_todos_success(self):
        todos = [{"content": "Test task", "status": "pending"}]
        # Call the tool function directly via .func
        result = write_todos.func(todos=todos, runtime=self.mock_runtime)

        self.assertIsInstance(result, Command)
        self.assertEqual(result.update["todos"], todos)
        
        msg = result.update["messages"][0]
        self.assertIsInstance(msg, ToolMessage)
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.tool_call_id, "test_call_id")
        self.assertIn("Updated todo list to", msg.content)

    def test_write_todos_failure(self):
        # Pass an object that fails to format as string to trigger the exception block
        class FailingStr:
            def __str__(self):
                raise ValueError("Force string conversion failure")
            def __repr__(self):
                raise ValueError("Force string conversion failure")

        result = write_todos.func(todos=FailingStr(), runtime=self.mock_runtime)

        self.assertIsInstance(result, Command)
        self.assertNotIn("todos", result.update)
        
        msg = result.update["messages"][0]
        self.assertIsInstance(msg, ToolMessage)
        self.assertEqual(msg.status, "error")
        self.assertIn("Error", msg.content)

    # ==========================================
    # 2. read_todos Tests
    # ==========================================
    def test_read_todos_success(self):
        self.mock_runtime.state = {
            "todos": [
                {"content": "Task 1", "status": "pending"},
                {"content": "Task 2", "status": "completed"},
            ]
        }
        result = read_todos.func(runtime=self.mock_runtime)

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertIsInstance(msg, ToolMessage)
        self.assertEqual(msg.status, "success")
        self.assertIn("⏳ Task 1 (pending)", msg.content)
        self.assertIn("✅ Task 2 (completed)", msg.content)

    def test_read_todos_empty(self):
        self.mock_runtime.state = {"todos": []}
        result = read_todos.func(runtime=self.mock_runtime)

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertIsInstance(msg, ToolMessage)
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "No todos currently in the list.")

    # ==========================================
    # 3. bash_tool Tests
    # ==========================================
    @patch("app.agent_registry.tools.file_tools.CONTAINER_MANAGER")
    async def test_bash_tool_success(self, mock_container_manager):
        mock_container_manager.bash_tool_helper = AsyncMock(return_value=("output contents", False))
        
        result = await bash_tool.coroutine(
            description="Run command",
            command="echo hello",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "output contents")
        mock_container_manager.bash_tool_helper.assert_called_once_with(
            "test_thread_id", "echo hello", 90, False
        )

    @patch("app.agent_registry.tools.file_tools.CONTAINER_MANAGER")
    async def test_bash_tool_error(self, mock_container_manager):
        mock_container_manager.bash_tool_helper = AsyncMock(return_value=("error output", True))
        
        result = await bash_tool.coroutine(
            description="Run command",
            command="bad command",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "error")
        self.assertEqual(msg.content, "error output")

    # ==========================================
    # 4. view_file Tests
    # ==========================================
    @patch("app.agent_registry.tools.file_tools.view_container_path_content")
    async def test_view_file_success(self, mock_view_helper):
        mock_view_helper.return_value = "file content here"
        
        result = await view_file.coroutine(
            path="file.txt",
            description="View a file",
            runtime=self.mock_runtime,
            view_range=[1, 5],
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "file content here")
        mock_view_helper.assert_called_once_with(
            "test_thread_id", "file.txt", view_range=[1, 5], max_chars=None
        )

    @patch("app.agent_registry.tools.file_tools.view_container_path_content")
    async def test_view_file_error(self, mock_view_helper):
        mock_view_helper.side_effect = ContainerFileSystemError("File not found")
        
        result = await view_file.coroutine(
            path="file.txt",
            description="View a file",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "error")
        self.assertEqual(msg.content, "Error: File not found")

    # ==========================================
    # 5. str_replace Tests
    # ==========================================
    @patch("app.agent_registry.tools.file_tools.str_replace_in_container_file")
    async def test_str_replace_success(self, mock_replace_helper):
        mock_replace_helper.return_value = "Replaced 1 occurrence."
        
        result = await str_replace.coroutine(
            path="file.txt",
            old_string="old",
            new_string="new",
            description="Replace string",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "Replaced 1 occurrence.")
        mock_replace_helper.assert_called_once_with(
            "test_thread_id", "file.txt", "old", "new"
        )

    @patch("app.agent_registry.tools.file_tools.str_replace_in_container_file")
    async def test_str_replace_error(self, mock_replace_helper):
        mock_replace_helper.side_effect = Exception("System error")
        
        result = await str_replace.coroutine(
            path="file.txt",
            old_string="old",
            new_string="new",
            description="Replace string",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "error")
        self.assertEqual(msg.content, "Error: System error")

    # ==========================================
    # 6. create_file Tests
    # ==========================================
    @patch("app.agent_registry.tools.file_tools.create_container_file")
    async def test_create_file_success(self, mock_create_helper):
        mock_create_helper.return_value = "Created file."
        
        result = await create_file.coroutine(
            path="newfile.txt",
            file_text="hello",
            description="Create new file",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "Created file.")
        mock_create_helper.assert_called_once_with(
            "test_thread_id", "newfile.txt", "hello"
        )

    @patch("app.agent_registry.tools.file_tools.create_container_file")
    async def test_create_file_error(self, mock_create_helper):
        mock_create_helper.side_effect = ContainerFileSystemError("Permission denied")
        
        result = await create_file.coroutine(
            path="newfile.txt",
            file_text="hello",
            description="Create new file",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "error")
        self.assertEqual(msg.content, "Error: Permission denied")

    # ==========================================
    # 7. insert Tests
    # ==========================================
    @patch("app.agent_registry.tools.file_tools.insert_in_container_file")
    async def test_insert_success(self, mock_insert_helper):
        mock_insert_helper.return_value = "Inserted at line 2."
        
        result = await insert.coroutine(
            path="file.txt",
            insert_line=2,
            insert_text="inserted content",
            description="Insert text",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "Inserted at line 2.")
        mock_insert_helper.assert_called_once_with(
            "test_thread_id", "file.txt", 2, "inserted content"
        )

    @patch("app.agent_registry.tools.file_tools.insert_in_container_file")
    async def test_insert_error(self, mock_insert_helper):
        mock_insert_helper.side_effect = ContainerFileSystemError("Line out of range")
        
        result = await insert.coroutine(
            path="file.txt",
            insert_line=100,
            insert_text="inserted content",
            description="Insert text",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "error")
        self.assertEqual(msg.content, "Error: Line out of range")

    # ==========================================
    # 8. present_files Tests
    # ==========================================
    @patch("app.agent_registry.tools.file_tools.get_stream_writer")
    @patch("app.agent_registry.tools.file_tools.present_container_files")
    async def test_present_files_success(self, mock_present_helper, mock_get_stream_writer):
        records = [{"path": "file1.txt", "content": "xyz"}]
        mock_present_helper.return_value = ("Presented 1 files.", records)
        
        mock_writer = MagicMock()
        mock_get_stream_writer.return_value = mock_writer

        result = await present_files.coroutine(
            paths=["file1.txt"],
            description="Present file to user",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "success")
        self.assertEqual(msg.content, "Presented 1 files.")
        self.assertEqual(result.update["presented_files"], records)
        
        mock_get_stream_writer.assert_called_once()
        mock_writer.assert_called_once_with({"kind": "files.presented", "files": records})

    @patch("app.agent_registry.tools.file_tools.present_container_files")
    async def test_present_files_error(self, mock_present_helper):
        mock_present_helper.side_effect = ContainerFileSystemError("Could not present")
        
        result = await present_files.coroutine(
            paths=["file1.txt"],
            description="Present file to user",
            runtime=self.mock_runtime,
        )

        self.assertIsInstance(result, Command)
        msg = result.update["messages"][0]
        self.assertEqual(msg.status, "error")
        self.assertEqual(msg.content, "Error: Could not present")


if __name__ == "__main__":
    unittest.main()
