# Keryx Vivado integration.
# Sourced from Vivado_init.tcl. It only defines helper procs and, when the GUI
# command API is available, registers menu entries under Tools > Custom Commands.

if {![info exists keryx_endpoint]} {
    set keryx_endpoint "http://127.0.0.1:8000"
}

proc keryx_notify {message} {
    if {[llength [info commands tk_messageBox]] > 0} {
        catch {tk_messageBox -icon info -title "Keryx" -message $message}
    } else {
        puts "Keryx: $message"
    }
}

proc keryx_urlencode {value} {
    set result ""
    foreach char [split $value ""] {
        if {[regexp {[A-Za-z0-9._~/:-]} $char]} {
            append result $char
        } else {
            set code [scan $char %c]
            if {$code < 128} {
                append result [format "%%%02X" $code]
            } else {
                set bytes [encoding convertto utf-8 $char]
                set hex [binary encode hex $bytes]
                for {set i 0} {$i < [string length $hex]} {incr i 2} {
                    append result "%" [string range $hex $i [expr {$i + 1}]]
                }
            }
        }
    }
    return $result
}

proc keryx_current_xpr {} {
    if {[catch {set project [current_project]} error]} {
        return ""
    }
    if {$project eq ""} {
        return ""
    }
    if {[catch {set directory [get_property DIRECTORY $project]} error]} {
        return ""
    }
    if {[catch {set name [get_property NAME $project]} error]} {
        return ""
    }
    return [file join $directory "${name}.xpr"]
}

proc keryx_server_running {} {
    global keryx_endpoint
    set curl ""
    if {[auto_execok curl.exe] ne ""} {
        set curl [auto_execok curl.exe]
    } elseif {[auto_execok curl] ne ""} {
        set curl [auto_execok curl]
    }
    if {$curl eq ""} {
        return 1
    }
    if {[catch {exec $curl -s --max-time 1 "$keryx_endpoint/api/health"} body]} {
        return 0
    }
    return [expr {[string first "\"ok\":true" $body] >= 0}]
}

proc keryx_open_app_window {url} {
    if {$::tcl_platform(platform) ne "windows"} {
        return 0
    }
    # Prefer an Edge/Chrome app window: no browser tab, no address bar.
    # This is still an external window; Vivado has no embeddable webview API.
    set candidates [list \
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" \
        "C:/Program Files/Microsoft/Edge/Application/msedge.exe" \
        "C:/Program Files/Google/Chrome/Application/chrome.exe" \
        "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe" \
    ]
    foreach executable $candidates {
        if {![file exists $executable]} {
            continue
        }
        if {[catch {exec $executable --app=$url --window-size=1400,900 &} error]} {
            puts "Keryx: app window failed: $error"
        } else {
            return 1
        }
    }
    return 0
}

proc keryx_open_url {url} {
    if {[keryx_open_app_window $url]} {
        return
    }
    if {$::tcl_platform(platform) eq "windows"} {
        # Do not pass the URL through cmd.exe: cmd mangles percent-encoded
        # paths and '&' in query strings. ShellExecute via rundll32 keeps the
        # URL as one argument.
        if {[catch {exec rundll32.exe "url.dll,FileProtocolHandler" $url} error]} {
            if {[catch {exec powershell.exe -NoProfile -Command "Start-Process '$url'"} error2]} {
                keryx_notify "Unable to open browser: $error"
            }
        }
    } else {
        if {[catch {exec xdg-open $url} error]} {
            keryx_notify "Unable to open browser: $error"
        }
    }
}

proc keryx_open_workbench {} {
    global keryx_endpoint
    if {![keryx_server_running]} {
        keryx_notify "Keryx backend is not running. Run keryx serve first (port 8000)."
        return
    }
    keryx_open_url "${keryx_endpoint}/"
}

proc keryx_open_generate {} {
    global keryx_endpoint
    if {![keryx_server_running]} {
        keryx_notify "Keryx backend is not running. Run keryx serve first (port 8000)."
        return
    }
    keryx_open_url "${keryx_endpoint}/#generate"
}

proc keryx_open_current {args} {
    global keryx_endpoint
    set xpr [keryx_current_xpr]
    if {$xpr eq ""} {
        keryx_notify "Open a Vivado project first."
        return
    }
    if {![keryx_server_running]} {
        keryx_notify "Keryx backend is not running. Run keryx serve first (port 8000)."
        return
    }
    set url "${keryx_endpoint}/?vivado=[keryx_urlencode $xpr]&vivado_run=1#vivado"
    puts "Keryx: $url"
    keryx_open_url $url
}

proc keryx_open_reports {args} {
    global keryx_endpoint
    set xpr [keryx_current_xpr]
    if {$xpr eq ""} {
        keryx_notify "Open a Vivado project first."
        return
    }
    if {![keryx_server_running]} {
        keryx_notify "Keryx backend is not running. Run keryx serve first (port 8000)."
        return
    }
    set url "${keryx_endpoint}/?vivado=[keryx_urlencode $xpr]&vivado_run=1&vivado_reports=1#vivado"
    puts "Keryx: $url"
    keryx_open_url $url
}

proc keryx_register_gui_commands {} {
    if {[llength [info commands create_gui_custom_command]] == 0} {
        return
    }
    if {[catch {set existing [get_gui_custom_commands -quiet]} error]} {
        set existing {}
    }
    # Keryx owns its four commands.  The legacy Motocode names are removed
    # rather than re-registered: old custom commands persist in Vivado's user
    # commands.xml even after the startup hook is replaced, and would otherwise
    # leave missing-proc entries in a first-time Keryx menu.
    set owned {keryx_vivado_check keryx_vivado_reports keryx_workbench keryx_generate}
    set legacy_motocode {motocode_vivado_check motocode_vivado_reports motocode_workbench motocode_generate}
    set to_remove {}
    foreach name [concat $owned $legacy_motocode] {
        if {[lsearch -exact $existing $name] >= 0} {
            lappend to_remove $name
        }
    }
    if {[llength $to_remove] > 0} {
        if {[catch {remove_gui_custom_commands $to_remove} error]} {
            puts "Keryx: old menu cleanup failed: $error"
        }
    }
    set definitions {
        {keryx_vivado_check "Keryx: Check current project" "Open the Keryx check page for the current Vivado project" "keryx_open_current" 1}
        {keryx_vivado_reports "Keryx: Run methodology and timing checks" "Run report_methodology and check_timing, then open the result" "keryx_open_reports" 0}
        {keryx_workbench "Keryx: Open Keryx" "Open the Keryx workbench" "keryx_open_workbench" 0}
        {keryx_generate "Keryx: Generate code" "Open the Keryx code generation page" "keryx_open_generate" 0}
    }
    foreach definition $definitions {
        lassign $definition name menu description command toolbar
        set command_args [list -name $name -menu_name $menu -description $description -command $command]
        if {$toolbar} {
            lappend command_args -show_on_toolbar
        }
        if {[catch {eval create_gui_custom_command $command_args} error]} {
            puts "Keryx: custom command registration failed ($name): $error"
        }
    }
}

keryx_register_gui_commands
