/**
 * auth.js — Passwordless email OTP sign-in with Amazon Cognito.
 *
 * Talks to the public Cognito User Pools API directly with fetch(), so no
 * AWS SDK and no AWS credentials are needed in the browser. The app client
 * must have NO client secret and ALLOW_CUSTOM_AUTH + ALLOW_REFRESH_TOKEN_AUTH.
 *
 * Flow: signUp (first time only) -> startSignIn (email code sent) ->
 *       answerChallenge (code) -> tokens stored in localStorage.
 *
 * Roles come from the "cognito:groups" claim in the ID token. The UI uses
 * it only to choose screens; every API call is authorised on the server.
 */

import { ADMIN_GROUP, COGNITO_CLIENT_ID, COGNITO_REGION } from '../config';

const ENDPOINT = `https://cognito-idp.${COGNITO_REGION}.amazonaws.com/`;
const STORAGE_KEY = 'civicai_auth';

async function cognito(action, payload) {
    const response = await fetch(ENDPOINT, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-amz-json-1.1',
            'X-Amz-Target': `AWSCognitoIdentityProviderService.${action}`,
        },
        body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        const type = (data.__type || '').split('#').pop();
        const error = new Error(friendlyMessage(type, data.message));
        error.code = type;
        throw error;
    }
    return data;
}

function friendlyMessage(type, message) {
    switch (type) {
        case 'NotAuthorizedException':
            return 'Incorrect or expired code. Please request a new code.';
        case 'UserNotFoundException':
            return 'No account found for this email.';
        case 'TooManyRequestsException':
        case 'LimitExceededException':
            return 'Too many attempts. Please wait a minute and try again.';
        case 'UserLambdaValidationException':
            return 'Could not send the verification code. Please contact the administrator.';
        case 'InvalidParameterException':
            return message || 'Invalid input.';
        default:
            return message || 'Authentication failed. Please try again.';
    }
}

// Cognito requires a password even for passwordless users. It is random,
// never stored, and never used — sign-in always goes through the OTP.
function randomPassword() {
    const bytes = crypto.getRandomValues(new Uint8Array(24));
    const base = Array.from(bytes, (b) => b.toString(36)).join('');
    return `Aa1!${base}`.slice(0, 40);
}

export function decodeJwt(token) {
    try {
        const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
        const json = decodeURIComponent(
            atob(part).split('').map((c) => '%' + c.charCodeAt(0).toString(16).padStart(2, '0')).join('')
        );
        return JSON.parse(json);
    } catch {
        return null;
    }
}

function saveTokens(result, previous = {}) {
    const session = {
        idToken: result.IdToken,
        accessToken: result.AccessToken,
        refreshToken: result.RefreshToken || previous.refreshToken,
        expiresAt: Date.now() + (result.ExpiresIn || 3600) * 1000,
    };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
    return session;
}

function loadSession() {
    try {
        return JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    } catch {
        return null;
    }
}

export function getCurrentUser() {
    const session = loadSession();
    if (!session?.idToken) return null;
    const claims = decodeJwt(session.idToken);
    if (!claims) return null;
    const groups = claims['cognito:groups'] || [];
    return {
        id: claims.sub,
        email: claims.email,
        name: claims.name || claims.email,
        groups,
        role: groups.includes(ADMIN_GROUP) ? 'admin' : 'citizen',
    };
}

/** Return a valid ID token, refreshing it if it is about to expire. */
export async function getIdToken() {
    const session = loadSession();
    if (!session?.idToken) return null;
    if (Date.now() < session.expiresAt - 60_000) return session.idToken;
    if (!session.refreshToken) return null;
    try {
        const data = await cognito('InitiateAuth', {
            ClientId: COGNITO_CLIENT_ID,
            AuthFlow: 'REFRESH_TOKEN_AUTH',
            AuthParameters: { REFRESH_TOKEN: session.refreshToken },
        });
        return saveTokens(data.AuthenticationResult, session).idToken;
    } catch {
        signOut();
        return null;
    }
}

/**
 * Step 1: make sure the user exists, then ask Cognito to send a code.
 * Returns { session, destination } for step 2.
 */
export async function startSignIn(email, name) {
    const username = email.trim().toLowerCase();
    try {
        await cognito('SignUp', {
            ClientId: COGNITO_CLIENT_ID,
            Username: username,
            Password: randomPassword(),
            UserAttributes: [
                { Name: 'email', Value: username },
                { Name: 'name', Value: (name || '').trim() || username },
            ],
        });
    } catch (err) {
        if (err.code !== 'UsernameExistsException') throw err;
    }

    const data = await cognito('InitiateAuth', {
        ClientId: COGNITO_CLIENT_ID,
        AuthFlow: 'CUSTOM_AUTH',
        AuthParameters: { USERNAME: username },
    });
    return {
        username,
        session: data.Session,
        destination: data.ChallengeParameters?.destination || username,
    };
}

/** Step 2: submit the code. Resolves with the signed-in user. */
export async function answerChallenge({ username, session }, code) {
    const data = await cognito('RespondToAuthChallenge', {
        ClientId: COGNITO_CLIENT_ID,
        ChallengeName: 'CUSTOM_CHALLENGE',
        Session: session,
        ChallengeResponses: { USERNAME: username, ANSWER: code.trim() },
    });

    if (data.AuthenticationResult) {
        saveTokens(data.AuthenticationResult);
        return { user: getCurrentUser() };
    }
    // Wrong code but attempts remain: Cognito returns a new session.
    const error = new Error('Incorrect code. Please try again.');
    error.code = 'WrongCode';
    error.nextSession = data.Session;
    throw error;
}

export function signOut() {
    localStorage.removeItem(STORAGE_KEY);
}
