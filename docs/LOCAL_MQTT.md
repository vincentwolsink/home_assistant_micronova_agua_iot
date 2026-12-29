# Local MQTT
⚠️ This method requires you to spoof the DNS record of your stove vendor endpoint on your local network. If you don’t know how to do this, or don’t have the possibility to create custom DNS records in your router, this method won’t work for you.

Use an MQTT 3.1.1 broker or protocol-compatible endpoint reachable by both Home Assistant and the stove. Configure the endpoint before enabling local MQTT in Agua IOT.

1. Connect Agua IOT through the cloud once to cache device metadata and register maps.
2. Install a local MQTT app ([Mosquitto](https://github.com/home-assistant/apps/blob/master/mosquitto/DOCS.md)) if needed.
3. If the stove firmware requires the default `navel`/`navel!!` credentials, restrict that account to the required stove topics and the broker to your local network. Use separate credentials for Home Assistant.
4. Point the stove vendor hostname (find it in [const.py](https://github.com/vincentwolsink/home_assistant_micronova_agua_iot/blob/0b6fe6a255973d6e1ee973ee3ac7390752b56d9c/custom_components/aguaiot/const.py#L126)) to your MQTT broker using your router or local DNS service.
   - Some Wi-Fi modules (for example the Nobis Nobi-Fi dongle) connect with MQTTS on port 8883 instead of plain MQTT on port 1883. In that case the broker must also offer a TLS listener; see [Stoves that use MQTTS](#stoves-that-use-mqtts-port-8883).
5. In Agua IOT options, select **Local MQTT** as connection mode. Leave the host empty to use the existing Home Assistant MQTT integration. To use a separate broker connection, give its host, port and credentials. See [TLS for the Home Assistant connection](#tls-for-the-home-assistant-connection).
6. Save the settings. The mode is accepted after fresh readings arrive from every stove in the account.

Each stove has separate topics, register cache and application session. Configure the broker ACLs for the stove topics below. Stove firmware credentials may be shared and MQTT traffic is often unencrypted; use a trusted LAN.

Topics are `navel/<MAC>` and `master/responses/navel/<MAC>`, with 12 uppercase hexadecimal MAC digits. Retained responses are ignored and commands are never retained or automatically retried.

Polling reads RAM and the active setpoint/status registers listed in the cached model map, including EEPROM registers. Schedule settings are excluded. Reading EEPROM does not consume write cycles. The initial cache is not accepted as a live connection check.

Writes to EEPROM are subject to the shared per-stove budget described in [EEPROM protection](EEPROM.md).

Existing entity IDs and device registrations are retained; switching connection mode does not require removing the integration. One connection mode and one MQTT endpoint configuration apply to all stoves in an account.

Compatibility depends on the Navel protocol and a valid register map for the actual stove. A vendor hostname such as `remote.mcz.it` alone does not establish compatibility.

Register reads wait until the stove answers the Identity query. The endpoint must make the current Identity announcement available when the client connects. The learned registration code is saved in the Home Assistant private device cache for later starts and redacted from diagnostics.

## TLS for the Home Assistant connection

Prefer the shared Home Assistant MQTT integration with
[broker certificate validation](https://www.home-assistant.io/integrations/mqtt/#broker-certificate-validation)
enabled. Agua IOT then uses the existing broker connection and its certificate settings.

For a separate Agua IOT connection, enable **TLS** in the MQTT options and enter the
broker's TLS port (commonly 8883). Leave the CA certificate path empty to use the
system trust store, or enter the path to a PEM CA certificate accessible to the
Home Assistant process (for example `/ssl/mqtt-ca.crt`). The certificate must
match the hostname or IP address configured in the connection. A failed
verification stops the connection.

These options cover the Home Assistant connection. The stove connects to the
broker separately, using the protocol, credentials and certificate behavior
supported by its firmware. A stove that only supports plain MQTT still needs a
plain listener on the local network.

## Stoves that use MQTTS (port 8883)
Some Wi-Fi modules connect to the vendor hostname over MQTT with TLS (MQTTS) on port 8883. If your broker only listens on plain MQTT (port 1883), the stove never connects. The module gives up after about 20 seconds, drops its Wi-Fi connection and starts over, which can look like a Wi-Fi or network problem. Check your broker logs or capture the traffic: connection attempts on port 8883 mean you need a TLS listener.

On firmware that accepts a certificate from a local CA, you can create your own certificate authority and server certificate. Replace `<vendor-hostname>` with the hostname from step 4 (for example `nobis.agua-iot.com`) and `<broker-ip>` with the IP address of your broker:

```sh
# Certificate authority
openssl req -x509 -newkey rsa:2048 -days 3650 -nodes \
  -keyout ca.key -out ca.crt -subj "/CN=Local-Stove-CA"

# Server certificate for the vendor hostname
cat > san.cnf <<'EOF'
[req]
distinguished_name = req_distinguished_name
req_extensions = v3_req
prompt = no

[req_distinguished_name]
CN = <vendor-hostname>

[v3_req]
subjectAltName = @alt_names

[alt_names]
DNS.1 = <vendor-hostname>
IP.1 = <broker-ip>
EOF

openssl req -newkey rsa:2048 -nodes \
  -keyout server.key -out server.csr -config san.cnf

openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out server.crt -days 3650 -extensions v3_req -extfile san.cnf
```

Then add a TLS listener next to the plain listener. For a standalone Mosquitto broker:

```
listener 1883 0.0.0.0
allow_anonymous false
password_file /mosquitto/config/passwd

# MQTTS listener for the stove
listener 8883 0.0.0.0
cafile /mosquitto/certs/ca.crt
certfile /mosquitto/certs/server.crt
keyfile /mosquitto/certs/server.key
tls_version tlsv1.2
require_certificate false
```

With the Home Assistant Mosquitto app, copy `server.crt` and `server.key` to the `/ssl` folder and set `certfile` and `keyfile` in the app configuration; the app then also listens for TLS on port 8883.

Use the verified TLS connection described above for Home Assistant. Include the hostname or IP address used by Home Assistant in the broker's certificate subject alternative names.

After you restart the broker, the stove connections should show in the broker logs. If Agua IOT does not answer the stove within about 20 to 30 seconds, the stove drops the connection and tries again, so make sure local MQTT mode is enabled in Agua IOT and connected to the same broker.
