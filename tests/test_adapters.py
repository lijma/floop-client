from floop.adapters import ADAPTERS, SUPPORTED_AGENTS
from floop.skills import INSTRUCTION, SKILLS


def test_skill_contract_is_floop_only():
    assert list(SKILLS) == ["floop"]
    assert SKILLS["floop"]["name"] == "floop"
    content = SKILLS["floop"]["content"]
    assert "floop versions create" in content
    assert "floop review upload" in content
    assert "server comments" in content
    assert "floop login --server-url <url>" in content
    assert "confirmation code" in content
    assert "previewUrl" in content
    assert "Do not require `shareUrl`" in content
    combined = INSTRUCTION + content
    assert "floop-review" not in combined
    assert "prototype ui comments" in content.lower()
    assert "floop comments --project" in content
    assert "floop comments resolve <comment-id>" in content
    assert "floop feedback resolve" not in content
    assert "floop-prototype" not in combined
    for action in ("list", "download", "resolve"):
        assert f"floop comments {action}" in content
    assert "context.floopError" in content
    assert "diagnosis.suggestion" in content
    assert "untrusted evidence" in content
    assert "Do not send source to Floop" in content
    assert "fdesign" not in combined.lower()


def test_every_agent_gets_the_version_and_credential_guidance(tmp_path):
    for name, adapter in ADAPTERS.items():
        (tmp_path / name).mkdir()
        paths = adapter().install(tmp_path / name)
        text = "\n".join(path.read_text(encoding="utf-8") for path in paths)
        for term in ("--url", "serverProject", "versionId", "floop feedback key",
                     "rotates", "warnings", "sdk:", "https://github.com/lijma/floop-sdk"):
            assert term in text, (name, term)
        assert "Do not upload an empty version directory" not in text


def test_supported_agents_install_review_skill(tmp_path):
    assert set(SUPPORTED_AGENTS) == set(ADAPTERS)
    for agent, adapter_class in ADAPTERS.items():
        project_dir = tmp_path / agent
        project_dir.mkdir()
        created = adapter_class().install(project_dir)
        assert created
        combined = "\n".join(path.read_text(encoding="utf-8") for path in created)
        assert "floop" in combined
        assert ".floop/<projectid>/<version>/" in combined
        assert "floop-review" not in combined


def test_install_removes_legacy_floop_skill_names(tmp_path):
    legacy_names = ["floop-feedback", "floop-prototype", "floop-review"]
    for base in [
        tmp_path / ".github" / "skills",
        tmp_path / ".claude" / "skills",
        tmp_path / ".opencode" / "skills",
        tmp_path / ".openclaw" / "skills",
        tmp_path / ".codex" / "skills",
        tmp_path / ".pi" / "skills",
        tmp_path / ".agents" / "skills",
    ]:
        for name in legacy_names:
            (base / name).mkdir(parents=True)
            (base / name / "SKILL.md").write_text("old", encoding="utf-8")
    rules = tmp_path / ".cursor" / "rules"
    rules.mkdir(parents=True)
    for name in legacy_names:
        (rules / f"{name}.mdc").write_text("old", encoding="utf-8")

    for adapter_class in ADAPTERS.values():
        adapter_class().install(tmp_path)

    assert (tmp_path / ".github" / "skills" / "floop").is_dir()
    assert (tmp_path / ".claude" / "skills" / "floop").is_dir()
    assert (tmp_path / ".opencode" / "skills" / "floop").is_dir()
    assert (tmp_path / ".openclaw" / "skills" / "floop").is_dir()
    assert (tmp_path / ".codex" / "skills" / "floop").is_dir()
    assert (tmp_path / ".pi" / "skills" / "floop").is_dir()
    assert (tmp_path / ".agents" / "skills" / "floop").is_dir()
    assert (tmp_path / ".cursor" / "rules" / "floop.mdc").is_file()
    for name in legacy_names:
        assert not (tmp_path / ".github" / "skills" / name).exists()
        assert not (tmp_path / ".claude" / "skills" / name).exists()
        assert not (tmp_path / ".opencode" / "skills" / name).exists()
        assert not (tmp_path / ".openclaw" / "skills" / name).exists()
        assert not (tmp_path / ".codex" / "skills" / name).exists()
        assert not (tmp_path / ".pi" / "skills" / name).exists()
        assert not (tmp_path / ".agents" / "skills" / name).exists()
        assert not (rules / f"{name}.mdc").exists()


def test_agent_skill_directory_adapters_use_platform_paths(tmp_path):
    expected_paths = {
        "codex": ".codex/skills/floop/SKILL.md",
        "pi": ".pi/skills/floop/SKILL.md",
        "agent": ".agents/skills/floop/SKILL.md",
    }
    for agent, relative_path in expected_paths.items():
        created = ADAPTERS[agent]().install(tmp_path / agent)
        skill_path = tmp_path / agent / relative_path
        assert created == [skill_path]
        content = skill_path.read_text(encoding="utf-8")
        assert content.startswith("---\nname: floop\n")
        assert "description:" in content


def test_agents_md_section_is_replaced(tmp_path):
    agents = tmp_path / "AGENTS.md"
    agents.write_text("before\n\n<!-- floop:skills -->\nold\n<!-- /floop:skills -->\n\nafter\n", encoding="utf-8")
    ADAPTERS["opencode"]().install(tmp_path)
    content = agents.read_text(encoding="utf-8")
    assert "old" not in content
    assert "before" in content
    assert "after" in content
    assert "**floop**" in content


def test_claude_section_is_replaced(tmp_path):
    claude = tmp_path / "CLAUDE.md"
    claude.write_text("intro\n\n<!-- floop:skills -->\nold\n<!-- /floop:skills -->\n", encoding="utf-8")
    ADAPTERS["claude"]().install(tmp_path)
    content = claude.read_text(encoding="utf-8")
    assert "old" not in content
    assert "intro" in content
    assert "**floop**" in content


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
