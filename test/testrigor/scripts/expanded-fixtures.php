<?php
// Copyright (C) 2026 AntonioVCruz <54753874+AntonioVCruz@users.noreply.github.com>
// CLI-only fixtures for the disposable expanded browser profile.
if (PHP_SAPI !== 'cli') {
	exit(1);
}
require '/var/www/html/master.inc.php';
require_once DOL_DOCUMENT_ROOT.'/core/lib/admin.lib.php';
require_once DOL_DOCUMENT_ROOT.'/product/class/product.class.php';
require_once DOL_DOCUMENT_ROOT.'/product/stock/class/entrepot.class.php';
require_once DOL_DOCUMENT_ROOT.'/compta/bank/class/account.class.php';
if (!getenv('DOLI_E2E_FIXTURE_URL') || $dolibarr_main_url_root !== getenv('DOLI_E2E_FIXTURE_URL') || $user->fetch(0, 'e2e_admin') <= 0 || !$user->admin) {
	exit(2);
}

/**
 * Inspect the complete disposable business inventory through Dolibarr's DB layer.
 *
 * @param DoliDB $db Database connection
 * @return array<string,int|float> Counts and balances
 */
function expandedBrowserInventory($db)
{
	$result = array();
	foreach (array('societe', 'commande', 'facture', 'paiement', 'expedition', 'commande_fournisseur', 'facture_fourn', 'reception', 'product_fournisseur_price') as $tableName) {
		$sqlQuery = 'SELECT COUNT(*) AS n FROM '.$db->prefix().$tableName;
		$res = $db->query($sqlQuery);
		if (!$res) {
			exit(10);
		}
		$result[$tableName] = (int) $db->fetch_object($res)->n;
	}
	foreach (array('stock' => array('product_stock', 'reel'), 'bank_balance' => array('bank', 'amount')) as $key => $column) {
		$sqlQuery = 'SELECT SUM('.$column[1].') AS n FROM '.$db->prefix().$column[0];
		$res = $db->query($sqlQuery);
		if (!$res) {
			exit(11);
		}
		$result[$key] = (float) $db->fetch_object($res)->n;
	}
	return $result;
}

if (isset($argv[1]) && $argv[1] === 'status') {
	print json_encode(expandedBrowserInventory($db));
	exit(0);
}
if (!isset($argv[1]) || $argv[1] !== 'setup') {
	exit(12);
}
foreach (array('modProduct', 'modService', 'modStock', 'modExpedition', 'modFacture', 'modBanque', 'modFournisseur', 'modReception') as $moduleName) {
	$result = activateModule($moduleName);
	if (!empty($result['errors'])) {
		fwrite(STDERR, $moduleName.': '.implode('; ', $result['errors'])."\n");
		exit(3);
	}
	$conf->setValues($db);
}
$settings = array(
	'MAIN_REMOVE_DROPDOWN_CREATE_BUTTONS_ON_ORDER' => '1',
	'MAIN_BUTTON_SHOW_FULL_TITLE' => '1',
	'MAIN_NO_INPUT_PRICE_WITH_TAX' => '1',
	'STOCK_CALCULATE_ON_SHIPMENT' => '1',
	'STOCK_CALCULATE_ON_SHIPMENT_CLOSE' => '0',
	'STOCK_CALCULATE_ON_RECEPTION' => '1',
	'STOCK_CALCULATE_ON_RECEPTION_CLOSE' => '0',
	'STOCK_CALCULATE_ON_BILL' => '0',
	'STOCK_CALCULATE_ON_SUPPLIER_BILL' => '0',
	'STOCK_CALCULATE_ON_VALIDATE_ORDER' => '0',
	'SHIPMENT_DONT_PREFILL_QTY' => '0',
	'SUPPLIER_ORDER_NO_DIRECT_APPROVE' => '0',
	'MAIN_DISABLE_ALL_MAILS' => '1',
	'MAIN_LANG_DEFAULT' => 'en_US',
	'MAIN_MONNAIE' => 'EUR',
);
foreach ($settings as $settingName => $settingValue) {
	if (dolibarr_set_const($db, $settingName, $settingValue, 'chaine', 0, '', 1) <= 0) {
		exit(4);
	}
}
$conf->setValues($db);
$user->loadRights();
$product = new Product($db);
if ($product->fetch(0, 'DOLI-E2E-JOURNEY-PRODUCT') > 0) {
	exit(5);
}
$warehouse = new Entrepot($db);
$warehouse->label = 'DOLI-E2E-WH';
$warehouse->description = 'Isolated synthetic browser-test warehouse';
$warehouse->status = 1;
$warehouse->country_id = 1;
if ($warehouse->create($user) <= 0) {
	fwrite(STDERR, $warehouse->error);
	exit(6);
}
$product->ref = 'DOLI-E2E-JOURNEY-PRODUCT';
$product->label = 'DOLI E2E journey product';
$product->type = 0;
$product->status = 1;
$product->status_buy = 1;
$product->tva_tx = 20;
if ($product->create($user) <= 0 || $product->updatePrice(12.5, 'HT', $user, 20) <= 0) {
	fwrite(STDERR, $product->error);
	exit(7);
}
if ($product->correct_stock($user, $warehouse->id, 100, 0, 'DOLI-E2E isolated initial stock', 12.5) <= 0) {
	fwrite(STDERR, $product->error);
	exit(8);
}
$account = new Account($db);
$account->ref = 'E2E-BANK';
$account->label = 'DOLI E2E bank';
$account->type = 1;
$account->status = 0;
$account->country_id = 1;
$account->currency_code = 'EUR';
$account->date_solde = dol_now();
$account->balance = 0;
if ($account->create($user) <= 0) {
	fwrite(STDERR, $account->error);
	exit(9);
}
print json_encode(array('product_id' => $product->id, 'product_ref' => $product->ref, 'warehouse_id' => $warehouse->id, 'warehouse_ref' => $warehouse->label, 'bank_id' => $account->id, 'bank_ref' => $account->ref, 'settings' => $settings, 'version' => DOL_VERSION));
