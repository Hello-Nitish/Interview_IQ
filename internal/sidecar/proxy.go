package sidecar

import (
	"net/http"
	"net/http/httputil"
	"net/url"
)

// Handler serves the desktop window by forwarding every request to the sidecar.
//
// The shipped UI talks to the sidecar over HTTP and gets its bearer token injected into the page
// the sidecar serves. Inside the Wails window the page origin is http://wails.localhost, so without
// this proxy the UI would call a server that does not exist, and could never learn the sidecar's
// random port or token. Through the proxy the page is same-origin with the API and the sidecar's own
// token injection works unchanged.
//
// Until the sidecar is running, requests go to fallback (the embedded UI files), so the window still
// opens and the page can show its own error states.
func (m *Manager) Handler(fallback http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		base := m.BaseURL()
		if base == "" {
			fallback.ServeHTTP(w, r)
			return
		}
		target, err := url.Parse(base)
		if err != nil {
			http.Error(w, "sidecar address is invalid", http.StatusBadGateway)
			return
		}
		proxy := httputil.NewSingleHostReverseProxy(target)
		proxy.FlushInterval = -1 // stream responses as they arrive
		proxy.ErrorHandler = func(w http.ResponseWriter, _ *http.Request, _ error) {
			http.Error(w, "The analysis engine is not responding. Restart the app.", http.StatusBadGateway)
		}
		director := proxy.Director
		proxy.Director = func(req *http.Request) {
			director(req)
			req.Host = target.Host
			// The sidecar only ever talks to its own page; do not forward the window's origin.
			req.Header.Del("Origin")
		}
		proxy.ServeHTTP(w, r)
	})
}
