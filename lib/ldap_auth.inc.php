<?php

/*
define('DSA_SERVER',   'ldaps://dir.unibo.it:3269'); // Se non è in questa forma, non funziona

// Domini di posta elettronica
const DSA_DOMAINS = [
    'unibo.it',
    'studio.unibo.it',
    'esterni.unibo.it',
    'campusfc.dir.unibo.it'
];
*/

function ldapAuth($ldapUser, $ldapPass, $server = "ldaps//127.0.0.1:3269", $domains = []) {
    try {
        list($u, $d) = explode('@', $ldapUser);
        
        if ($u == "" || (count($domains) > 0 && !in_array($d, $domains))) {
            return false;
        }
        
        $dsaConn = @ldap_connect($server);
        if (!$dsaConn) return null;
        
        ldap_set_option($dsaConn, LDAP_OPT_PROTOCOL_VERSION, 3);
        ldap_set_option($dsaConn, LDAP_OPT_REFERRALS, 0);
        
        $ldapbind = @ldap_bind($dsaConn, $ldapUser, $ldapPass);
        
        if (!$ldapbind) {
            ldap_close($dsaConn);
            return false;
        }
        
        ldap_close($dsaConn);
        return true;
        
    } catch (Exception $e) {
        return null;
    }
}
