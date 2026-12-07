package org.geotrailmaps.signin

import org.geotrailmaps.signin.ArcGisOAuth.Redirect
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class ArcGisOAuthTest {
    /** RFC 7636 appendix B: a verifier and the challenge the RFC gives for it. Independent of our own code. */
    @Test
    fun challengeMatchesTheRfcExample() {
        assertEquals("E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM", ArcGisOAuth.challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"))
    }

    @Test
    fun verifiersAreLongEnoughUseOnlyAllowedCharactersAndDiffer() {
        val a = ArcGisOAuth.newVerifier()
        assertTrue(a.length in 43..128)
        assertTrue(a.matches(Regex("[A-Za-z0-9._~-]+")))
        assertNotEquals(a, ArcGisOAuth.newVerifier())
        assertNotEquals(ArcGisOAuth.newState(), ArcGisOAuth.newState())
    }

    @Test
    fun theAuthorizeAddressCarriesEveryParameterEncoded() {
        val url = ArcGisOAuth.authorizeUrl("https://www.arcgis.com/", "CHAL", "ST ATE")
        assertTrue(url, url.startsWith("https://www.arcgis.com/sharing/rest/oauth2/authorize?"))
        for (p in listOf(
            "client_id=2P18AiuN0H0lLufF", "response_type=code", "redirect_uri=pathcast%3A%2F%2Fauth",
            "code_challenge=CHAL", "code_challenge_method=S256", "state=ST+ATE", "expiration=20160",
        )) assertTrue("$p in $url", url.contains(p))
        assertFalse(url.contains("secret"))
    }

    @Test
    fun anEnterprisePortalGetsItsOwnEndpoints() {
        assertEquals("https://gis.example.org/portal/sharing/rest/oauth2/token", ArcGisOAuth.tokenUrl(" https://gis.example.org/portal/ "))
    }

    @Test
    fun theCodeRequestHasTheFieldsEsriListsAndNoSecret() {
        val body = ArcGisOAuth.codeRequest("a/b", "VER")
        assertEquals(
            "client_id=2P18AiuN0H0lLufF&grant_type=authorization_code&code=a%2Fb&redirect_uri=pathcast%3A%2F%2Fauth&code_verifier=VER&f=json",
            body,
        )
    }

    @Test
    fun theRefreshRequestHasTheFieldsEsriLists() {
        assertEquals("client_id=2P18AiuN0H0lLufF&grant_type=refresh_token&refresh_token=R%2B1&f=json", ArcGisOAuth.refreshRequest("R+1"))
    }

    @Test
    fun aGoodRedirectGivesItsCode() {
        assertEquals(Redirect.Code("KIV 31"), ArcGisOAuth.parseRedirect("pathcast://auth?code=KIV%2031&state=S1", "S1"))
    }

    @Test
    fun aRedirectWithAnotherStateIsRefused() {
        assertTrue(ArcGisOAuth.parseRedirect("pathcast://auth?code=C&state=other", "S1") is Redirect.Failed)
        assertTrue(ArcGisOAuth.parseRedirect("pathcast://auth?code=C", "S1") is Redirect.Failed)
        // Nothing was asked for: nothing is accepted.
        assertTrue(ArcGisOAuth.parseRedirect("pathcast://auth?code=C&state=S1", null) is Redirect.Failed)
    }

    @Test
    fun aRedirectToAnotherAddressIsRefused() {
        assertTrue(ArcGisOAuth.parseRedirect("pathcast://elsewhere?code=C&state=S1", "S1") is Redirect.Failed)
        assertTrue(ArcGisOAuth.parseRedirect("https://auth?code=C&state=S1", "S1") is Redirect.Failed)
    }

    @Test
    fun aDeniedSignInGivesItsReason() {
        val r = ArcGisOAuth.parseRedirect("pathcast://auth?error=access_denied&error_description=The%20user%20said%20no&state=S1", "S1")
        assertEquals(Redirect.Failed("The user said no"), r)
        assertEquals(Redirect.Failed("access_denied"), ArcGisOAuth.parseRedirect("pathcast://auth?error=access_denied&state=S1", "S1"))
    }

    private val answer = mapOf(
        "access_token" to "AT", "expires_in" to 1800, "username" to "someone", "ssl" to true,
        "refresh_token" to "RT", "refresh_token_expires_in" to 1209600,
    )

    @Test
    fun tokensAreReadWithTheirExpiryTimes() {
        val t = ArcGisOAuth.parseTokens(answer, now = 1_000_000L)
        assertEquals("AT", t.accessToken)
        assertEquals(1_000_000L + 1_800_000L, t.accessExpiresAt)
        assertEquals("RT", t.refreshToken)
        assertEquals(1_000_000L + 1_209_600_000L, t.refreshExpiresAt)
        assertEquals("someone", t.username)
    }

    @Test
    fun anErrorAnswerFailsWithItsTextEvenIfItCameWithHttp200() {
        val body = mapOf("error" to mapOf("code" to 400, "error" to "invalid_request", "error_description" to "Invalid PKCE code_challenge_verifier"))
        try {
            ArcGisOAuth.parseTokens(body, 0L)
            fail("should have thrown")
        } catch (e: ArcGisOAuth.SignInException) {
            assertEquals("Invalid PKCE code_challenge_verifier", e.message)
        }
    }

    @Test
    fun anAnswerWithoutATokenOrExpiryFails() {
        for (bad in listOf(emptyMap(), mapOf("access_token" to "AT"))) {
            try {
                ArcGisOAuth.parseTokens(bad, 0L)
                fail("should have thrown for $bad")
            } catch (_: ArcGisOAuth.SignInException) {
            }
        }
    }

    @Test
    fun aRefreshKeepsTheOldRefreshTokenAndUsername() {
        val first = ArcGisOAuth.parseTokens(answer, 0L)
        val refreshed = ArcGisOAuth.parseTokens(mapOf("access_token" to "AT2", "expires_in" to 1800), 2_000_000L)
        val merged = ArcGisOAuth.afterRefresh(first, refreshed)
        assertEquals("AT2", merged.accessToken)
        assertEquals(2_000_000L + 1_800_000L, merged.accessExpiresAt)
        assertEquals("RT", merged.refreshToken)
        assertEquals(first.refreshExpiresAt, merged.refreshExpiresAt)
        assertEquals("someone", merged.username)
        // A new refresh token replaces the old one.
        val rotated = ArcGisOAuth.afterRefresh(first, ArcGisOAuth.parseTokens(answer + ("refresh_token" to "RT2"), 5_000L))
        assertEquals("RT2", rotated.refreshToken)
    }

    @Test
    fun aTokenNearExpiryIsRefreshedFirst() {
        assertTrue(ArcGisOAuth.needsRefresh(accessExpiresAt = 10 * 60_000L + 1, now = 6 * 60_000L))
        assertFalse(ArcGisOAuth.needsRefresh(accessExpiresAt = 20 * 60_000L, now = 6 * 60_000L))
    }

    @Test
    fun photosAreCreditedWithTheProfilesNameElseTheUsername() {
        val self = mapOf<String, Any?>("username" to "walker_1", "firstName" to "Ada", "lastName" to "Walker", "fullName" to "A. Walker")
        assertEquals("Ada Walker", ArcGisOAuth.profileName(self))
        assertEquals("Ada", ArcGisOAuth.profileName(self + ("lastName" to " ")))
        assertEquals("A. Walker", ArcGisOAuth.profileName(self + ("firstName" to "") + ("lastName" to null)))
        assertEquals("walker_1", ArcGisOAuth.profileName(mapOf("username" to "walker_1")))
        assertEquals(null, ArcGisOAuth.profileName(mapOf("error" to mapOf("code" to 498))))
        assertEquals(null, ArcGisOAuth.profileName(emptyMap()))
    }
}
