"""
Debug configuration for TI-Nspire USB protocol.
Enable this to see detailed USB communication logs
"""
import logging

# Configure logging for the protocol module
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Enable debug logging for the protocol module
logging.getLogger('link.protocol').setLevel(logging.DEBUG)
