package com.budgetlk.app.sms

object SmsFilter {

    private val OTP_PATTERNS = listOf(
        Regex("\\bOTP\\b", RegexOption.IGNORE_CASE),
        Regex("one.?time.?(password|pin|code)", RegexOption.IGNORE_CASE),
        Regex("verification.?code", RegexOption.IGNORE_CASE),
        Regex("do not share", RegexOption.IGNORE_CASE),
        Regex("don.?t share", RegexOption.IGNORE_CASE),
        Regex("secret.?code", RegexOption.IGNORE_CASE),
        Regex("security.?code", RegexOption.IGNORE_CASE),
        Regex("login.?code", RegexOption.IGNORE_CASE),
        Regex("auth.?code", RegexOption.IGNORE_CASE),
        Regex("\\b\\d{4,8}\\b.{0,30}valid for", RegexOption.IGNORE_CASE),
        Regex("expires? in \\d+ min", RegexOption.IGNORE_CASE),
        Regex("pin.{0,10}change", RegexOption.IGNORE_CASE),
    )

    private val BANK_SENDERS = setOf(
        "0000000000", // placeholder test number (original removed before publishing)
        "COMBANK", "COMB",
        "SAMPATH", "SAMPATHBK",
        "HNB", "HNBBANK",
        "BOC", "BOCSL",
        "PEOPLES", "PB",
        "SEYLAN", "SEYLANBK",
        "NTB", "NATIONS",
        "NSB", "NSBSL",
        "AMEX", "AMERICANEX",
        "DFCC", "DFCCBANK",
        "UNION", "UNIONBANK",
        "PABC", "PANASIA",
        "MCB", "MCBSL",
        "HSBC", "HSBCLK",
        "SC", "SCBANK", "STANCHART",
    )

    /**
     * Returns true if the SMS should be forwarded to the server.
     *
     * Rules applied in order:
     *   1. OTP / sensitive keyword block (checked first, regardless of sender)
     *   2. Sender whitelist
     *   3. Minimum content check
     */
    fun shouldForward(sender: String, body: String): Boolean {
        if (containsOtp(body)) return false
        if (!isKnownBank(sender)) return false
        if (!hasMinimumContent(body)) return false
        return true
    }

    fun containsOtp(body: String): Boolean =
        OTP_PATTERNS.any { it.containsMatchIn(body) }

    fun isKnownBank(sender: String): Boolean =
        BANK_SENDERS.contains(sender.uppercase().trim())

    fun hasMinimumContent(body: String): Boolean =
        body.length >= 20 && body.any { it.isDigit() }
}
