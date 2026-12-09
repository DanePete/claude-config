<?php
/**
 * Download Total theme packages (the theme and its bundled plugins) with the site's own licence.
 *
 * Run from the project root, inside ddev, against a DB pulled from live:
 *
 *   cp vendor/augustash/claude-config/templates/wordpress/total-theme-packages.php .
 *   ddev wp eval-file total-theme-packages.php https://example.com total=6.8.1 js_composer=9.1
 *   rm total-theme-packages.php
 *
 * The first argument is the live site_url(): the domain the licence is registered to. It must
 * match exactly (scheme, www or not), or activating it registers a NEW domain against a
 * one-site licence. Read it from live, never from the address bar:
 * `terminus wp <site>.live -- option get siteurl`. sal's live answers http:// behind an
 * https site, and a guessed https:// activated a second domain (2026-12-03). Each further argument is slug=version; the theme is `total`, the bundled
 * plugins are `total-theme-core`, `js_composer`, `templatera`, `revslider`. Versions come from
 * the new theme's inc/plugins/registry.php (VERSION_* constants), so fetch `total` first.
 *
 * Why this is needed: Total only downloads to a domain it has activated, and treats
 * *.ddev.site as production, so `wp theme update` from ddev fails and activating the licence
 * there would spend its one slot. Re-activating the registered domain is idempotent on
 * Total's server (License_Manager::refresh_activation_token says so), and the packages
 * endpoint then answers for that domain.
 *
 * The purchase code is read from the `totaltheme_license` option and never printed. Zips land
 * in the project root as <slug>-<version>.zip; move them out before anything else.
 */

defined( 'ABSPATH' ) || exit;

$args   = isset( $args ) && is_array( $args ) ? $args : array(); // eval-file passes these in local scope.
$domain = array_shift( $args );
$key    = (string) get_option( 'totaltheme_license' );
$api    = 'https://my.totalwptheme.com/wp-json/twpt/v1/';

if ( ! $domain || ! $args ) {
	WP_CLI::error( 'Usage: wp eval-file total-theme-packages.php <live site_url> <slug=version>...' );
}
if ( ! preg_match( '/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i', $key ) ) {
	WP_CLI::error( 'No Total purchase code in totaltheme_license. Pull the DB from live first.' );
}

$encoded = rawurlencode( untrailingslashit( $domain ) );

$activate = wp_remote_post( $api . 'license/activate/', array( 'timeout' => 20, 'body' => array( 'key' => $key, 'domain' => $encoded ) ) );
$body     = json_decode( wp_remote_retrieve_body( $activate ) );
if ( empty( $body->activated ) ) {
	WP_CLI::error( 'Activation for ' . $domain . ' refused: ' . ( $body->error ?? wp_remote_retrieve_response_code( $activate ) ) );
}
$token = is_string( $body->token ?? null ) ? $body->token : '';

foreach ( $args as $pair ) {
	list( $slug, $version ) = array_pad( explode( '=', $pair, 2 ), 2, '' );
	$request = array( 'key' => $key, 'domain' => $encoded );
	if ( $token ) {
		$request['token'] = $token;
	}
	$response = wp_remote_post( $api . 'packages/' . rawurlencode( $slug ) . '/' . rawurlencode( $version ), array( 'timeout' => 20, 'body' => $request ) );
	$package  = json_decode( wp_remote_retrieve_body( $response ) );
	if ( empty( $package->url ) ) {
		WP_CLI::warning( "$slug $version: " . ( $package->code ?? wp_remote_retrieve_response_code( $response ) ) );
		continue;
	}
	$file = ABSPATH . "$slug-$version.zip";
	$zip  = wp_remote_get( $package->url, array( 'timeout' => 120, 'stream' => true, 'filename' => $file ) );
	if ( is_wp_error( $zip ) || 200 !== wp_remote_retrieve_response_code( $zip ) ) {
		WP_CLI::warning( "$slug $version: download failed" );
		continue;
	}
	WP_CLI::success( "$slug $version → " . basename( $file ) . ' (' . size_format( filesize( $file ) ) . ')' );
}
