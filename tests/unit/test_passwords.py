from app.adapters.passwords import Argon2PasswordHasher


def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)


def test_hash_is_argon2id() -> None:
    digest = hasher().hash("strong-pass")
    assert digest.startswith("$argon2id$")


def test_hash_differs_for_same_password() -> None:
    first = hasher().hash("strong-pass")
    second = hasher().hash("strong-pass")
    assert first != second


def test_verify_accepts_original_password() -> None:
    instance = hasher()
    assert instance.verify(instance.hash("strong-pass"), "strong-pass") is True


def test_verify_rejects_other_password() -> None:
    instance = hasher()
    assert instance.verify(instance.hash("strong-pass"), "another-pass") is False


def test_verify_rejects_broken_hash() -> None:
    assert hasher().verify("not-a-hash", "strong-pass") is False
