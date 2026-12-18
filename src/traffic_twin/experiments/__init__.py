"""Signal-controller experiments on a corridor subnetwork (S6).

``subnet`` cuts the corridor out of the valley network, ``demand`` builds
synthetic gateway-to-gateway demand, ``controllers`` is the interface a signal
controller implements, ``runner`` executes and measures one run, and ``plan``
expands a config into runs. All demand is synthetic and uncalibrated.
"""
