use tauri::Manager;
use tauri_plugin_shell::ShellExt;
use tauri_plugin_shell::process::CommandChild;
use std::sync::Mutex;

/// Holds the sidecar child process handle for graceful shutdown.
pub struct SidecarState(pub Mutex<Option<CommandChild>>);

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_shell::init())
        .manage(SidecarState(Mutex::new(None)))
        .setup(|app| {
            let sidecar_command = app.shell().sidecar("sidecar").map_err(|e| {
                eprintln!("Failed to create sidecar command: {e}");
                e
            })?;

            let (_rx, child) = sidecar_command.spawn().map_err(|e| {
                eprintln!("Failed to spawn sidecar: {e}");
                e
            })?;

            // Store child handle so we can shut it down on window close
            let state = app.state::<SidecarState>();
            let mut guard = state.0.lock().unwrap();
            *guard = Some(child);

            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                // Only shutdown sidecar when the main window is destroyed,
                // not when overlay windows (region-selector, recording-border) close.
                if window.label() == "main" {
                    // Close all overlay windows before shutting down
                    close_overlay_windows(window.app_handle());
                    shutdown_sidecar(window.app_handle());
                }
            }
        })
        .invoke_handler(tauri::generate_handler![])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

fn close_overlay_windows(app: &tauri::AppHandle) {
    for label in &["recording-border", "region-selector"] {
        if let Some(win) = app.get_webview_window(label) {
            let _ = win.destroy();
        }
    }
}

fn shutdown_sidecar(app: &tauri::AppHandle) {
    let state = app.state::<SidecarState>();
    if let Ok(mut guard) = state.0.lock() {
        if let Some(mut child) = guard.take() {
            if let Err(e) = child.write(b"q\n") {
                eprintln!("Failed to send shutdown signal to sidecar: {e}");
            };
        };
    };
}
