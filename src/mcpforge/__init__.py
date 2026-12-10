"""mcpforge: scaffold, test and ship Model Context Protocol servers in Python."""

from mcpforge.harness import (
    ForgeTestHarness,
    PromptRenderOutcome,
    ResourceReadOutcome,
    SchemaValidationError,
    ServerSchemaReport,
    ToolCallOutcome,
    avalidate_server_schemas,
    validate_server_schemas,
)
from mcpforge.inspector import (
    InspectorReport,
    InspectorSession,
    JsonRpcFrame,
    load_server_object,
)
from mcpforge.scaffold import (
    ScaffoldConfig,
    ScaffoldResult,
    scaffold_project,
)
from mcpforge.transcript import (
    GoldenTranscript,
    assert_transcript_matches,
    load_golden_transcript,
    save_golden_transcript,
)

__version__ = "0.1.0"

__all__ = [
    "ForgeTestHarness",
    "GoldenTranscript",
    "InspectorReport",
    "InspectorSession",
    "JsonRpcFrame",
    "PromptRenderOutcome",
    "ResourceReadOutcome",
    "ScaffoldConfig",
    "ScaffoldResult",
    "SchemaValidationError",
    "ServerSchemaReport",
    "ToolCallOutcome",
    "__version__",
    "assert_transcript_matches",
    "avalidate_server_schemas",
    "load_golden_transcript",
    "load_server_object",
    "save_golden_transcript",
    "scaffold_project",
    "validate_server_schemas",
]
