"""The apps as processes of their own: the dashboard's side of galaxia_interface's protocol.

    capabilities    `check`: what an app may call, checked on every call whichever way it came -- its backend's, over
                    its connection; its panel's, over postMessage
    calls           each call of galaxia_interface's definition, served by what the dashboard already does
    process         an app's process: started when it is needed, restarted after it dies, stopped with the dashboard,
                    its log kept; ProcessApp, what the app host (app_host.py) holds of it
"""
