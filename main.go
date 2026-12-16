package main

import (
	"embed"
	"io/fs"
	"net/http"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/options/windows"
)

//go:embed all:frontend/dist
var assets embed.FS

func main() {
	// Create an instance of the app structure
	app := NewApp()

	// The window is served through the sidecar (see sidecar.Manager.Handler): the page is then
	// same-origin with the API and receives the sidecar's token. The embedded files are only the
	// fallback for the moment before the sidecar is up, or if it fails to start.
	uiFiles, err := fs.Sub(assets, "frontend/dist")
	if err != nil {
		println("Error:", err.Error())
		return
	}

	// Create application with options
	err = wails.Run(&options.App{
		Title:     "InterviewIQ — AI Placement Coach",
		Width:     1280,
		Height:    860,
		MinWidth:  960,
		MinHeight: 650,
		AssetServer: &assetserver.Options{
			Handler: app.sidecarManager.Handler(http.FileServer(http.FS(uiFiles))),
		},
		BackgroundColour: &options.RGBA{R: 248, G: 250, B: 252, A: 255}, // #F8FAFC
		OnStartup:        app.startup,
		OnDomReady:       app.domReady,
		OnShutdown:       app.shutdown,
		Bind: []interface{}{
			app,
		},
		Windows: &windows.Options{
			WebviewIsTransparent: false,
			WindowIsTranslucent:  false,
			DisableWindowIcon:    false,
		},
	})

	if err != nil {
		println("Error:", err.Error())
	}
}
