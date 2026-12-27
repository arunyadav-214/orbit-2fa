"""Standard test values from RFC 6238, Appendix B."""
import unittest
from tokens import Account, InputError, parse_uri, check_unique, decode_key, totp


class TokenTests(unittest.TestCase):
    def test_rfc6238_appendix_b(self):
        values = [
            (59,          "94287082", "46119246", "90693936"),
            (1111111109,  "07081804", "68084774", "25091201"),
            (1111111111,  "14050471", "67062674", "99943326"),
            (1234567890,  "89005924", "91819424", "93441116"),
            (2000000000,  "69279037", "90698825", "38618901"),
            (20000000000, "65353130", "77737706", "47863826"),
        ]
        for timestamp, *expected in values:
            for algo, length, result in zip(("SHA1", "SHA256", "SHA512"), (20, 32, 64), expected):
                with self.subTest(time=timestamp, algo=algo):
                    secret = (b"1234567890"*7)[:length]
                    self.assertEqual(totp(secret, timestamp, algo, 8), result)
                    self.assertEqual(totp(secret, timestamp, algo, 6), result[-6:])

    def test_rollover(self):
        a = Account("Site", "test", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
        self.assertEqual(a.code(29.99), "755224")
        self.assertEqual(a.remaining(29.99), 1)
        self.assertEqual(a.remaining(30), 30)
        self.assertEqual(a.code(30), "287082")
        self.assertEqual(a.code(59.99), a.code(30))

    def test_base32(self):
        self.assertEqual(decode_key("jbsw y3dp-ehpk 3pxp"), b"Hello!\xde\xad\xbe\xef")
        for bad in ("", "ABCD", "!!!!!!", "ABCD01AB234SC422", "JBSWY3DPEHPK3PXP=",
                    "JBSWY3DPEHPK3PXPAAZ", "é"*17, "A"*513):
            with self.subTest(key=bad), self.assertRaises(InputError):
                decode_key(bad)

    def test_uri(self):
        a = parse_uri("otpauth://totp/Acme%20Mail%3Atest%40example.org?"
                      "issuer=Acme%20Mail&secret=JBSWY3DPEHPK3PXP&algorithm=SHA256&digits=8&period=60")
        self.assertEqual((a.service, a.username), ("Acme Mail", "test@example.org"))
        self.assertEqual((a.algorithm, a.digits, a.period), ("SHA256", 8, 60))
        self.assertEqual(a.code(59), a.code(0))
        self.assertEqual(a.remaining(60), 60)
        self.assertNotIn(a.secret, repr(a))

    def test_missing_issuer(self):
        a = parse_uri("otpauth://totp/Mail?secret=JBSWY3DPEHPK3PXP")
        self.assertEqual(a, Account("Mail", "", "JBSWY3DPEHPK3PXP"))

    def test_reject_unsupported_or_ambiguous_links(self):
        uri = "otpauth://totp/Acme:a?secret=JBSWY3DPEHPK3PXP"
        cases = [uri + suffix for suffix in (
            "&secret=B", "&period=-1", "&period=0", "&digits=7", "&issuer=Other",
            "&counter=1", "&algorithm=MD5", "&algorithm=SHA1&ALGORITHM=SHA256", "#fragment")]
        cases += [uri.replace("totp", "hotp"), uri.replace("otpauth", "https"),
                  uri.replace("Acme", "%FF"), uri.replace("Acme", "%3n"), "otpauth://totp/Mail"]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(InputError):
                parse_uri(case)

    def test_duplicates(self):
        a = Account("Site", "a", "JBSWY3DPEHPK3PXP")
        b = Account("Another", "", "jbsw-y3dp-ehpk-3pxp")
        c = Account("site", "A", "GEZDGNBVGY3TQOJQ")
        for item in (b, c):
            with self.assertRaises(InputError):
                check_unique([a], item)
        check_unique([a], a, 0)
