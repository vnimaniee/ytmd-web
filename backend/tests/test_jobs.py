from app import jobs as jobs_module


def test_sweeper_only_removes_expired_job_files(jobs, monkeypatch):
    expired = jobs.create()
    fresh = jobs.create()
    expired.created_at = 100
    fresh.created_at = 200
    (expired.out_dir / "partial.mp3").write_bytes(b"partial")
    monkeypatch.setattr(jobs_module.time, "time", lambda: 201)

    jobs.sweep()

    assert jobs.get(expired.id) is None
    assert not expired.out_dir.exists()
    assert jobs.get(fresh.id) is fresh
    assert fresh.out_dir.is_dir()


def test_cleanup_is_idempotent_and_does_not_remove_other_jobs(jobs):
    first = jobs.create()
    second = jobs.create()
    jobs.cleanup(first.id)
    jobs.cleanup(first.id)
    assert not first.out_dir.exists()
    assert jobs.get(second.id) is second
    assert second.out_dir.is_dir()
