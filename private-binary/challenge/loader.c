#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/init.h>
#include <linux/fs.h>
#include <linux/mm.h>
#include <linux/mman.h>
#include <linux/string.h>
#include <linux/errno.h>
#include <linux/binfmts.h>
#include <linux/personality.h>
#include <linux/processor.h>
#include <linux/sched/task_stack.h>
#include <linux/uaccess.h>

MODULE_DESCRIPTION("Private Encrypted Binary Format");
MODULE_AUTHOR("Red Team");
MODULE_LICENSE("GPL");

static struct linux_binfmt encfile_fmt;

static int load_encfile_binary(struct linux_binprm *bprm)
{
    long const loadaddr = 0x10000;
    char const *ext;
    loff_t filesize;
    int r;

    // RC4 Variables
    unsigned char S[256];
    char key[] = "BSIDES_SF_2026";
    int keylen = 14;
    int i, j = 0, idx;
    unsigned char temp, k, val;
    unsigned char __user *ptr;

    // 1. Identify our format
    ext = strrchr(bprm->filename, '.');
    if (!ext || strcmp(ext, ".enc"))
        return -ENOEXEC;

    // 2. Prepare the process space (Kernel 6.x updated function)
    r = begin_new_exec(bprm);
    if (r) return r;

    set_personality(PER_LINUX);

    // 3. Determine filesize and define memory regions
    filesize = generic_file_llseek(bprm->file, 0, SEEK_END);
    generic_file_llseek(bprm->file, 0, SEEK_SET);

    current->mm->start_code = loadaddr;
    current->mm->end_code = loadaddr + filesize;

    // Set up the stack at the top of memory
    r = setup_arg_pages(bprm, STACK_TOP, EXSTACK_DEFAULT);
    if (r) return r;

    // 4. Map the encrypted file into the process's memory space
    r = vm_mmap(bprm->file, loadaddr, filesize,
                PROT_READ | PROT_WRITE | PROT_EXEC,
                MAP_FIXED | MAP_PRIVATE, 0);
    if (r < 0) return r;

    // 5. RC4 Decryption in User Space
    ptr = (unsigned char __user *)loadaddr;

    // KSA
    for (i = 0; i < 256; i++) S[i] = i;
    for (i = 0; i < 256; i++) {
        j = (j + S[i] + key[i % keylen]) % 256;
        temp = S[i]; S[i] = S[j]; S[j] = temp;
    }

    // PRGA
    i = 0; j = 0;
    for (idx = 0; idx < filesize; idx++) {
        i = (i + 1) % 256;
        j = (j + S[i]) % 256;
        temp = S[i]; S[i] = S[j]; S[j] = temp;
        k = S[(S[i] + S[j]) % 256];

        get_user(val, ptr + idx);
        val ^= k;
        put_user(val, ptr + idx);
    }

    // 6. Start execution! (Kernel 6.x register access)
    start_thread(task_pt_regs(current), loadaddr, current->mm->start_stack);

    return 0;
}

// Kernel 6.x updated struct (Removed deprecated members)
static struct linux_binfmt encfile_fmt = {
    .module = THIS_MODULE,
    .load_binary = load_encfile_binary
};

static int __init encfile_start(void)
{
    // The register_binfmt signature occasionally requires an insert function in newer kernels,
    // but the standard pointer pass still works in 6.19
    insert_binfmt(&encfile_fmt);
    printk(KERN_INFO "Private Binary format (.enc) registered.\n");
    return 0;
}

static void __exit encfile_end(void)
{
    unregister_binfmt(&encfile_fmt);
    printk(KERN_INFO "Private Binary format unregistered.\n");
}

module_init(encfile_start);
module_exit(encfile_end);
