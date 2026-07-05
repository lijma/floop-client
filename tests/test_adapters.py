from floop.adapters import ADAPTERS, SUPPORTED_AGENTS
from floop.skills import INSTRUCTION, SKILLS


def test_skill_contract_is_review_only():
    assert list(SKILLS) == ["review"]
    content = SKILLS["review"]["content"]
    assert "floop versions create" in content
    assert "floop review upload" in content
    assert "fppt owns" in content
    assert "fdesign owns" in content
    assert "design tokens" in INSTRUCTION


def test_supported_agents_install_review_skill(tmp_path):
    assert set(SUPPORTED_AGENTS) == set(ADAPTERS)
    for agent, adapter_class in ADAPTERS.items():
        project_dir = tmp_path / agent
        project_dir.mkdir()
        created = adapter_class().install(project_dir)
        assert created
        combined = "\n".join(path.read_text(encoding="utf-8") for path in created)
        assert "floop-client" in combined
        assert ".floop/projects/<project>/versions/<version>/" in combined
        assert "floop-review" in combined or agent in {"cursor", "trae", "qwen-code"}


def test_agents_md_section_is_replaced(tmp_path):
    agents = tmp_path / "AGENTS.md"
    agents.write_text("before\n\n<!-- floop:skills -->\nold\n<!-- /floop:skills -->\n\nafter\n", encoding="utf-8")
    ADAPTERS["opencode"]().install(tmp_path)
    content = agents.read_text(encoding="utf-8")
    assert "old" not in content
    assert "before" in content
    assert "after" in content
    assert "floop-review" in content


def test_claude_section_is_replaced(tmp_path):
    claude = tmp_path / "CLAUDE.md"
    claude.write_text("intro\n\n<!-- floop:skills -->\nold\n<!-- /floop:skills -->\n", encoding="utf-8")
    ADAPTERS["claude"]().install(tmp_path)
    content = claude.read_text(encoding="utf-8")
    assert "old" not in content
    assert "intro" in content
    assert "floop-review" in content


def test_adapter_append_and_missing_marker_paths(tmp_path):
    claude_dir = tmp_path / "claude_append"
    claude_dir.mkdir()
    (claude_dir / "CLAUDE.md").write_text("intro\n", encoding="utf-8")
    ADAPTERS["claude"]().install(claude_dir)
    assert "intro" in (claude_dir / "CLAUDE.md").read_text(encoding="utf-8")

    claude_new = tmp_path / "claude_new"
    claude_new.mkdir()
    ADAPTERS["claude"]().install(claude_new)
    assert (claude_new / "CLAUDE.md").is_file()

    claude_no_end = tmp_path / "claude_no_end"
    claude_no_end.mkdir()
    (claude_no_end / "CLAUDE.md").write_text("x\n<!-- floop:skills -->\nold\n", encoding="utf-8")
    ADAPTERS["claude"]().install(claude_no_end)
    assert "old" not in (claude_no_end / "CLAUDE.md").read_text(encoding="utf-8")

    qwen_append = tmp_path / "qwen_append"
    qwen_append.mkdir()
    (qwen_append / "AGENTS.md").write_text("intro\n", encoding="utf-8")
    ADAPTERS["qwen-code"]().install(qwen_append)
    assert "intro" in (qwen_append / "AGENTS.md").read_text(encoding="utf-8")

    openclaw_no_end = tmp_path / "openclaw_no_end"
    openclaw_no_end.mkdir()
    (openclaw_no_end / "AGENTS.md").write_text("x\n<!-- floop:skills -->\nold\n", encoding="utf-8")
    ADAPTERS["openclaw"]().install(openclaw_no_end)
    assert "old" not in (openclaw_no_end / "AGENTS.md").read_text(encoding="utf-8")
