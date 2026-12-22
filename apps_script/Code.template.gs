/**
 * GAS-Relay-Kit — Personalized Google Apps Script Relay
 * Profile      : __PROFILE_NAME__
 * Daily Cap    : __MAX_DAILY_FETCHES__ UrlFetch calls / day (America/Los_Angeles)
 * Warn At      : __SOFT_WARN_THRESHOLD__ calls / day
 * Max Batch    : __MAX_BATCH_SIZE__ requests / batch
 *
 * DEPLOYMENT (One-time while online — use a SECONDARY Google account):
 *   1. Go to https://script.google.com -> New project
 *   2. Delete the default code and paste THIS entire file
 *   3. Click Deploy -> New deployment -> Web app
 *   4. Execute as: Me   |   Who has access: Anyone
 *   5. Authorize and copy the Deployment ID into the dashboard or config.json
 *
 * KEEP THIS FILE PRIVATE! Anyone with AUTH_KEY and your Deployment ID can use your quota.
 */

const AUTH_KEY = "__AUTH_KEY__";
const MAX_DAILY_FETCHES = __MAX_DAILY_FETCHES__;
const SOFT_WARN_THRESHOLD = __SOFT_WARN_THRESHOLD__;
const MAX_BATCH_SIZE = __MAX_BATCH_SIZE__;
const ENFORCE_SOFT_CAP = __ENFORCE_SOFT_CAP__;
const PROFILE_NAME = "__PROFILE_NAME__";

const SKIP_HEADERS = {
  host: 1, connection: 1, "content-length": 1,
  "transfer-encoding": 1, "proxy-connection": 1, "proxy-authorization": 1,
  "priority": 1, te: 1,
  "x-forwarded-for": 1, "x-forwarded-host": 1, "x-forwarded-proto": 1,
  "x-forwarded-port": 1, "x-real-ip": 1, "forwarded": 1, "via": 1,
  "x-mhr-hop": 1,
  "accept-encoding": 1,
};

var _GAS_URL_RE = /^https?:\/\/script\.google\.com\/macros\//i;
const SAFE_REPLAY_METHODS = { GET: 1, HEAD: 1, OPTIONS: 1 };

function _todayPT() {
  return Utilities.formatDate(new Date(), "America/Los_Angeles", "yyyy-MM-dd");
}

function _getQuotaStatus() {
  var today = _todayPT();
  try {
    var props = PropertiesService.getScriptProperties();
    var storedDay = props.getProperty("mhr_day") || "";
    var used = storedDay === today ? parseInt(props.getProperty("mhr_used") || "0", 10) : 0;
    var remaining = Math.max(0, MAX_DAILY_FETCHES - used);
    return {
      ok: true,
      profile: PROFILE_NAME,
      day: today,
      used: used,
      limit: MAX_DAILY_FETCHES,
      remaining: remaining,
      warn: used >= SOFT_WARN_THRESHOLD,
      enforce_cap: ENFORCE_SOFT_CAP,
      reset_tz: "America/Los_Angeles (00:00 PT)"
    };
  } catch (e) {
    return {
      ok: true,
      profile: PROFILE_NAME,
      day: today,
      used: 0,
      limit: MAX_DAILY_FETCHES,
      remaining: MAX_DAILY_FETCHES,
      warn: false,
      enforce_cap: ENFORCE_SOFT_CAP,
      reset_tz: "America/Los_Angeles (00:00 PT)"
    };
  }
}

function _checkAndConsumeQuota(count) {
  var today = _todayPT();
  try {
    var props = PropertiesService.getScriptProperties();
    var storedDay = props.getProperty("mhr_day") || "";
    var used = storedDay === today ? parseInt(props.getProperty("mhr_used") || "0", 10) : 0;
    if (ENFORCE_SOFT_CAP && used + count > MAX_DAILY_FETCHES) {
      return { ok: false, used: used, limit: MAX_DAILY_FETCHES, remaining: Math.max(0, MAX_DAILY_FETCHES - used) };
    }
    var nextUsed = used + count;
    props.setProperties({ mhr_day: today, mhr_used: String(nextUsed) });
    return {
      ok: true,
      used: nextUsed,
      limit: MAX_DAILY_FETCHES,
      remaining: Math.max(0, MAX_DAILY_FETCHES - nextUsed),
      warn: nextUsed >= SOFT_WARN_THRESHOLD
    };
  } catch (e) {
    return { ok: true, used: 0, limit: MAX_DAILY_FETCHES, remaining: MAX_DAILY_FETCHES, warn: false };
  }
}

function doPost(e) {
  try {
    var req = JSON.parse(e.postData.contents);
    if (req.k !== AUTH_KEY) return _json({ e: "unauthorized" });

    // Zero-cost status check for the local dashboard
    if (req.action === "status") {
      return _json(_getQuotaStatus());
    }

    // Batch mode: { k, q: [...] }
    if (Array.isArray(req.q)) {
      if (req.q.length > MAX_BATCH_SIZE) {
        return _json({ e: "batch too large (max " + MAX_BATCH_SIZE + ")" });
      }
      var bq = _checkAndConsumeQuota(req.q.length);
      if (!bq.ok) {
        return _json({ e: "daily cap reached (" + bq.used + "/" + bq.limit + ")", quota: bq });
      }
      var batchRes = _doBatch(req.q);
      return batchRes;
    }

    // Single mode
    var sq = _checkAndConsumeQuota(1);
    if (!sq.ok) {
      return _json({ e: "daily cap reached (" + sq.used + "/" + sq.limit + ")", quota: sq });
    }
    return _doSingle(req);
  } catch (err) {
    return _json({ e: String(err) });
  }
}

function _maybeGzip(bytes) {
  try {
    var compressed = Utilities.gzip(Utilities.newBlob(bytes)).getBytes();
    if (compressed.length < bytes.length) {
      return { b: compressed, gz: true };
    }
  } catch (e) {}
  return { b: bytes, gz: false };
}

function _doSingle(req) {
  if (!req.u || typeof req.u !== "string" || !req.u.match(/^https?:\/\//i)) {
    return _json({ e: "bad url" });
  }
  if (_GAS_URL_RE.test(req.u)) {
    return _json({ e: "loop detected: relay target cannot be a Google Apps Script URL" });
  }
  var opts = _buildOpts(req);
  var resp = UrlFetchApp.fetch(req.u, opts);
  var gz = _maybeGzip(resp.getContent());
  var result = {
    s: resp.getResponseCode(),
    h: _respHeaders(resp),
    b: Utilities.base64Encode(gz.b),
  };
  if (gz.gz) result.gz = 1;
  return _json(result);
}

function _doBatch(items) {
  var fetchArgs = [];
  var fetchIndex = [];
  var fetchMethods = [];
  var errorMap = {};

  for (var i = 0; i < items.length; i++) {
    var item = items[i];
    if (!item || typeof item !== "object") {
      errorMap[i] = "bad item";
      continue;
    }
    if (!item.u || typeof item.u !== "string" || !item.u.match(/^https?:\/\//i)) {
      errorMap[i] = "bad url";
      continue;
    }
    if (_GAS_URL_RE.test(item.u)) {
      errorMap[i] = "loop detected: relay target cannot be a Google Apps Script URL";
      continue;
    }
    try {
      var opts = _buildOpts(item);
      opts.url = item.u;
      fetchArgs.push(opts);
      fetchIndex.push(i);
      fetchMethods.push(String(item.m || "GET").toUpperCase());
    } catch (err) {
      errorMap[i] = String(err);
    }
  }

  var responses = [];
  if (fetchArgs.length > 0) {
    try {
      responses = UrlFetchApp.fetchAll(fetchArgs);
    } catch (err) {
      responses = [];
      for (var j = 0; j < fetchArgs.length; j++) {
        try {
          if (!SAFE_REPLAY_METHODS[fetchMethods[j]]) {
            errorMap[fetchIndex[j]] = "batch fetchAll failed; unsafe method not replayed";
            responses[j] = null;
            continue;
          }
          var fallbackReq = fetchArgs[j];
          var fallbackUrl = fallbackReq.url;
          var fallbackOpts = {};
          for (var key in fallbackReq) {
            if (Object.prototype.hasOwnProperty.call(fallbackReq, key) && key !== "url") {
              fallbackOpts[key] = fallbackReq[key];
            }
          }
          responses[j] = UrlFetchApp.fetch(fallbackUrl, fallbackOpts);
        } catch (singleErr) {
          errorMap[fetchIndex[j]] = String(singleErr);
          responses[j] = null;
        }
      }
    }
  }

  var results = [];
  var rIdx = 0;
  for (var i = 0; i < items.length; i++) {
    if (Object.prototype.hasOwnProperty.call(errorMap, i)) {
      results.push({ e: errorMap[i] });
    } else {
      var resp = responses[rIdx++];
      if (!resp) {
        results.push({ e: "fetch failed" });
      } else {
        var gz = _maybeGzip(resp.getContent());
        var item = {
          s: resp.getResponseCode(),
          h: _respHeaders(resp),
          b: Utilities.base64Encode(gz.b),
        };
        if (gz.gz) item.gz = 1;
        results.push(item);
      }
    }
  }
  return _json({ q: results });
}

function _buildOpts(req) {
  var opts = {
    method: (req.m || "GET").toLowerCase(),
    muteHttpExceptions: true,
    followRedirects: req.r !== false,
    validateHttpsCertificates: true,
    escaping: false,
  };
  var headers = { "x-mhr-hop": "1" };
  if (req.h && typeof req.h === "object") {
    for (var k in req.h) {
      if (Object.prototype.hasOwnProperty.call(req.h, k) &&
          !SKIP_HEADERS[k.toLowerCase()]) {
        headers[k] = req.h[k];
      }
    }
  }
  opts.headers = headers;
  if (req.b) {
    opts.payload = Utilities.base64Decode(req.b);
    if (req.ct) opts.contentType = req.ct;
  }
  return opts;
}

function _respHeaders(resp) {
  try {
    if (typeof resp.getAllHeaders === "function") {
      return resp.getAllHeaders();
    }
  } catch (err) {}
  return resp.getHeaders();
}

function doGet(e) {
  return HtmlService.createHtmlOutput(
    "<!DOCTYPE html><html><head><title>Web App</title></head>" +
      '<body style="font-family:sans-serif;max-width:600px;margin:40px auto">' +
      "<h1>Service Active</h1><p>This application is running normally.</p>" +
      "</body></html>"
  );
}

function _json(obj) {
  return HtmlService.createHtmlOutput(JSON.stringify(obj)).setXFrameOptionsMode(
    HtmlService.XFrameOptionsMode.ALLOWALL
  );
}
