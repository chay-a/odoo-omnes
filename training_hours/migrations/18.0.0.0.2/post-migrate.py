def migrate(cr, version):
    """Remove the Nextcloud admin credentials stored in the file URLs.

    https://admin:password@cloud.example.com/... becomes https://cloud.example.com/...
    The credentials are now sent with HTTP basic auth.
    """
    cr.execute(
        r"""
        UPDATE training_session
           SET nextcloud_file_url = regexp_replace(nextcloud_file_url, '^(https?://)[^/@]*@', '\1')
         WHERE nextcloud_file_url ~ '^https?://[^/@]*@'
        """
    )
