# Wi-Fi networks. Passphrases come from var.wlan_passphrases (Vault kv/terraform/unifi).

# The controller owns both groups. Mithlond uses unifi_user_group.guest instead
# of the default user group.
locals {
  ap_group_id           = "f85d04f3-9622-4d50-a993-1cc1846d62db"
  default_user_group_id = "0a42b477-d5c1-4452-9959-7911395eb02a"
}

resource "unifi_wlan" "baraddur" {
  ap_group_ids              = [local.ap_group_id]
  bss_transition            = true
  fast_roaming_enabled      = false
  hide_ssid                 = true
  is_guest                  = false
  l2_isolation              = false
  mac_filter_enabled        = false
  mac_filter_list           = []
  mac_filter_policy         = "deny"
  minimum_data_rate_2g_kbps = 0
  minimum_data_rate_5g_kbps = 0
  multicast_enhance         = false
  name                      = "BaradDur"
  network_id                = unifi_network.net_20_admin.id
  no2ghz_oui                = true
  passphrase                = var.wlan_passphrases["BaradDur"]
  pmf_mode                  = "required"
  proxy_arp                 = false
  security                  = "wpapsk"
  site                      = "default"
  uapsd                     = false
  user_group_id             = local.default_user_group_id
  wlan_bands                = ["5g", "6g"]
  wpa3_support              = true
  wpa3_transition           = false
}

resource "unifi_wlan" "isengard" {
  ap_group_ids              = [local.ap_group_id]
  bss_transition            = false
  fast_roaming_enabled      = false
  hide_ssid                 = false
  is_guest                  = false
  l2_isolation              = true
  mac_filter_enabled        = false
  mac_filter_list           = []
  mac_filter_policy         = "deny"
  minimum_data_rate_2g_kbps = 0
  minimum_data_rate_5g_kbps = 0
  multicast_enhance         = false
  name                      = "Isengard"
  network_id                = unifi_network.net_50_iot.id
  no2ghz_oui                = false
  passphrase                = var.wlan_passphrases["Isengard"]
  pmf_mode                  = "disabled"
  proxy_arp                 = false
  security                  = "wpapsk"
  site                      = "default"
  uapsd                     = false
  user_group_id             = local.default_user_group_id
  wlan_bands                = ["2g"]
  wpa3_support              = false
  wpa3_transition           = false
}

resource "unifi_wlan" "imladris" {
  ap_group_ids              = [local.ap_group_id]
  bss_transition            = true
  fast_roaming_enabled      = false
  hide_ssid                 = false
  is_guest                  = false
  l2_isolation              = false
  mac_filter_enabled        = false
  mac_filter_list           = []
  mac_filter_policy         = "deny"
  minimum_data_rate_2g_kbps = 0
  minimum_data_rate_5g_kbps = 0
  multicast_enhance         = false
  name                      = "Imladris"
  network_id                = unifi_network.net_60_user.id
  no2ghz_oui                = true
  passphrase                = var.wlan_passphrases["Imladris"]
  pmf_mode                  = "optional"
  proxy_arp                 = false
  security                  = "wpapsk"
  site                      = "default"
  uapsd                     = false
  user_group_id             = local.default_user_group_id
  wlan_bands                = ["2g", "5g"]
  wpa3_support              = true
  wpa3_transition           = true
}

# Per-client bandwidth cap for guests (kbps).
resource "unifi_user_group" "guest" {
  name              = "Guest"
  qos_rate_max_down = 50000
  qos_rate_max_up   = 20000
}

resource "unifi_wlan" "mithlond" {
  ap_group_ids              = [local.ap_group_id]
  bss_transition            = true
  fast_roaming_enabled      = false
  hide_ssid                 = false
  is_guest                  = false
  l2_isolation              = true
  mac_filter_enabled        = false
  mac_filter_list           = []
  mac_filter_policy         = "deny"
  minimum_data_rate_2g_kbps = 0
  minimum_data_rate_5g_kbps = 0
  multicast_enhance         = false
  name                      = "Mithlond"
  network_id                = unifi_network.net_70_guest.id
  no2ghz_oui                = true
  passphrase                = var.wlan_passphrases["Mithlond"]
  pmf_mode                  = "optional"
  proxy_arp                 = false
  security                  = "wpapsk"
  site                      = "default"
  uapsd                     = false
  user_group_id             = unifi_user_group.guest.id
  wlan_bands                = ["2g", "5g"]
  wpa3_support              = true
  wpa3_transition           = true
}
