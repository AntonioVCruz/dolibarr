#!/usr/bin/env bash
# Copyright (C) 2026 AntonioVCruz <54753874+AntonioVCruz@users.noreply.github.com>
set -euo pipefail
umask 077
case "${1:-install}" in
	install | configure) ;;
	*) echo 'Usage: provision.sh [install|configure]' >&2; exit 1 ;;
esac
cd /var/www/html/install
if [[ ${1:-install} == install && ! -f /var/www/documents/install.lock ]]; then
	cat > ./install.forced.php <<'PHP_INSTALL'
<?php
// Disposable E2E environment only. Values are supplied by the local installer.
$force_install_noedit = 2;
$force_install_nophpinfo = true;
$force_install_main_data_root = '/var/www/documents';
$force_install_mainforcehttps = false;
$force_install_database = 'dolibarr_e2e';
$force_install_type = 'mysqli';
$force_install_dbserver = 'db';
$force_install_port = 3306;
$force_install_prefix = 'llx_';
$force_install_createdatabase = false;
$force_install_databaselogin = 'dolibarr_e2e';
$force_install_databasepass = getenv('DOLI_E2E_DB_PASSWORD');
$force_install_createuser = false;
$force_install_dolibarrlogin = 'e2e_admin';
$force_install_dolibarrpassword = getenv('DOLI_E2E_ADMIN_PASSWORD');
$force_install_lockinstall = true;
$force_install_module = 'modSociete,modCommande';
PHP_INSTALL
	if [[ ! -e /var/www/html/conf/conf.php ]]; then
		install -m 600 -o www-data -g www-data /dev/null /var/www/html/conf/conf.php
	fi
	# Installer output may include configuration details; retain it only in-container.
	php step1.php set en_US /var/www/html /var/www/documents "$DOLI_E2E_URL" > /var/www/documents/e2e-install-step1.log 2>&1
	test -s /var/www/html/conf/conf.php
	php step2.php set en_US > /var/www/documents/e2e-install-step2.log 2>&1
	php step5.php '' '' en_US set > /var/www/documents/e2e-install-step5.log 2>&1
	chown -R www-data:www-data /var/www/documents /var/www/html/conf
fi
php <<'PHP_CONFIG'
<?php
// Run through CLI inside the disposable source-built E2E container.
if (PHP_SAPI !== 'cli') {
	exit(1);
}
require '/var/www/html/master.inc.php';
require_once DOL_DOCUMENT_ROOT.'/core/lib/admin.lib.php';
/** @var DoliDB $db */
/** @var Conf $conf */
/** @var User $user */
'@phan-var-force DoliDB $db';
'@phan-var-force Conf $conf';
'@phan-var-force User $user';

if ($user->fetch(0, 'e2e_admin') <= 0 || !$user->admin) {
	fwrite(STDERR, "E2E administrator missing\n");
	exit(1);
}
$user->loadRights();
$settings = array(
	'MAIN_INFO_SOCIETE_NOM' => 'Dolibarr E2E synthetic company',
	'MAIN_INFO_SOCIETE_COUNTRY' => '1:FR:France',
	'MAIN_MONNAIE' => 'EUR',
	'MAIN_LANG_DEFAULT' => 'en_US',
	'MAIN_DISABLE_ALL_MAILS' => '1',
	'MAIN_BUTTON_SHOW_FULL_TITLE' => '1',
	'MAIN_INFO_SOCIETE_SETUP_TODO_WARNING' => '0',
	'MAIN_FIRST_PING_OK_ID' => 'disabled',
);
foreach ($settings as $settingName => $settingValue) {
	if (dolibarr_set_const($db, $settingName, $settingValue, 'chaine', 0, '', 1) <= 0) {
		fwrite(STDERR, "E2E configuration failed\n");
		exit(1);
	}
}
if (!isModEnabled('societe') || !isModEnabled('order')) {
	fwrite(STDERR, "Required E2E modules missing\n");
	exit(1);
}
print "E2E configuration ready: ".DOL_VERSION."\n";
$db->close();
PHP_CONFIG
