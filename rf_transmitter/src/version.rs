use serde::Serialize;

commitment_issues::include_metadata!();

#[derive(Serialize)]
pub(crate) struct VersionResponse {
    schema_version: u8,
    compile_time: &'static str,
    commit_hash: &'static str,
    is_dirty_build: bool,
    tag_description: &'static str,
    last_author: &'static str,
}

impl VersionResponse {
    pub(crate) fn current() -> Self {
        Self {
            schema_version: metadata::schema(),
            compile_time: metadata::compile_time(),
            commit_hash: metadata::short_hash(),
            is_dirty_build: metadata::is_dirty(),
            tag_description: metadata::tag_describe().trim_end_matches('\0'),
            last_author: metadata::last_author(),
        }
    }
}
