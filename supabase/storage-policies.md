# Supabase Storage Bucket Policies
# Run these in the Supabase Dashboard under Storage > Policies

## Bucket: user-files

### Policy 1: Users can upload to their own folder
```sql
CREATE POLICY "Users can upload to own folder" ON storage.objects
FOR INSERT 
WITH CHECK (
    bucket_id = 'user-files' 
    AND auth.uid()::text = (storage.foldername(name))[1]
);
```

### Policy 2: Users can view their own files
```sql
CREATE POLICY "Users can view own files" ON storage.objects
FOR SELECT 
USING (
    bucket_id = 'user-files' 
    AND auth.uid()::text = (storage.foldername(name))[1]
);
```

### Policy 3: Users can delete their own files
```sql
CREATE POLICY "Users can delete own files" ON storage.objects
FOR DELETE 
USING (
    bucket_id = 'user-files' 
    AND auth.uid()::text = (storage.foldername(name))[1]
);
```

## Setup Instructions

1. Go to Supabase Dashboard > Storage
2. Create a new bucket called `user-files`
3. Keep it as a **private** bucket (not public)
4. Go to Policies tab and add the above policies

## Important Note on Clerk Auth Mapping & RLS Caveat

The FastAPI backend accesses Supabase Storage with the `service_role` key and verifies
every request's Clerk JWT and project ownership before reading, writing, or deleting
files. Storage paths are scoped by the deterministic UUIDv5 derived from the Clerk user ID:

`{uuid5(NAMESPACE_URL, "clerk:<clerk_user_id>")}/{project_id}/{sanitized_filename}`

> **Caveat on Clerk `sub` vs UUIDv5:** Clerk JWT `sub` claims are strings like
> `user_2abc...` rather than UUIDs. Because the policies above compare `auth.uid()::text`
> against the first folder segment (which the backend writes as a deterministic UUIDv5),
> direct client-side Supabase Storage access using a raw Clerk JWT will **not** match
> `auth.uid()` unless you either:
> 1. Route all storage access through the FastAPI backend (the current architecture), or
> 2. Issue a custom JWT/claim containing the exact UUIDv5 matching the folder prefix.

In production, keep the `user-files` bucket private and never expose the `service_role` key
to clients.
